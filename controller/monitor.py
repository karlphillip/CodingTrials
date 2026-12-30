"""Read-only checkpoints. Only sealed runs go through full offline verification."""

from functools import lru_cache
import json
import time

from engineering import reporting
from tools.operations import need

from .core import results as evidence
from . import protocol, report
from .rounds import protocol as rounds


def controller(folder):
    # A recorded active session can outlive its controller. Never create a lock file.
    import fcntl
    try:
        with (folder / ".writer").open("rb") as lock:
            try:
                fcntl.flock(lock, fcntl.LOCK_SH | fcntl.LOCK_NB)
            except BlockingIOError:
                return True
            return False
    except OSError:
        return None


@lru_cache(maxsize=1)
def _active_manifest(raw):
    # Rebuilding every project on every tick competes with the run. Only reuse
    # validation for byte-identical manifests. Always recheck rows and the lock.
    manifest = json.loads(raw)
    if manifest["protocol"].get("version") == rounds.VERSION:
        rounds.validate(manifest)
    else:
        protocol.validate(manifest, reading=True)
    return manifest


def snapshot(folder, *, details=False):
    complete = (folder / "complete.json").is_file()
    if complete:
        if rounds.is_current(folder):
            from .rounds import report as current
            m, rows, _ = current.load(folder)
        else:
            m, rows, _ = report.load(folder)
    else:
        m = _active_manifest((folder / "manifest.json").read_bytes())
        rows = evidence.rows_from(folder)
    order = m["protocol"]["schedule"]
    need([[r["id"], r["trial"]] for r in rows] == order[:len(rows)], "Wrong checkpoint order")
    sessions = reporting.read_sessions(folder)
    key = max(sessions, default=None)
    last = sessions.get(key, {})
    held = controller(folder)
    count = len(rows)
    state = last.get("state", "starting")
    if complete:
        state = "verified"
    elif held:
        state = "running" if count < len(order) else "finalizing"
    elif held is False:
        state = "interrupted" if last.get("state") == "interrupted" else "incomplete"
    else:
        state = "unknown"
    if m["protocol"]["version"] == rounds.VERSION:
        elapsed = sum(r["round1_s"] + (r["round2_s"] or 0) for r in rows)
    else:
        elapsed = sum(r["clock"]["end_s"] - r["clock"]["start_s"] for r in rows)
    eta = elapsed * (len(order)-count) / count if count and state == "running" else None
    status = dict(state=state, session=key, recorded_state=last.get("state"), writer_locked=held,
                saved=count, total=len(order), last_update_utc=last.get("at_utc"),
                next_unsaved=order[count] if count < len(order) else None,
                estimated_remaining_s=round(eta) if eta is not None else None, verified=complete)
    if details:
        status.update(progress(m, rows))
    return status


def progress(manifest, rows):
    """Only numeric aggregates and public identifiers reach the live view."""
    p = manifest["protocol"]
    domains = {}
    tasks = {t["id"]: t["domain"] for t in p["tasks"]}
    for domain in tasks.values():
        group = domains.setdefault(domain, dict(total=0, saved=0, direct=0, assisted=0))
        group["total"] += p["repeats"]
    for row in rows:
        group = domains[tasks[row["id"]]]
        group["saved"] += 1
        for stage in ("direct", "assisted"):
            group[stage] += int(row[stage]["solved"])
    calls = [call for r in rows for call in r["requests"].values()]
    seconds = sum(call["generation_s"] for call in calls)
    tokens = [call.get("completion_tokens") for call in calls]
    rate = sum(tokens) / seconds if seconds and all(type(n) is int for n in tokens) else None
    return dict(label=manifest["label"], model=manifest["model"], pack=p["pack"],
                difficulty=p.get("difficulty", "all"), gpu=p["gpu_sampling"], domains=domains,
                requests=len(calls), repairs=len(calls) - len(rows), tokens_per_s=rate)


def show(folder, watch=False, as_json=False):
    while True:
        s = snapshot(folder)
        eta = s["estimated_remaining_s"]
        task = s["next_unsaved"]
        text = (f"{s['state']} · {s['saved']}/{s['total']} saved · session {s['session']} · "
                f"last checkpoint {s['last_update_utc']}")
        if task:
            text += f" · next unsaved {task[0]} repeat {task[1]}"
        if eta is not None:
            text += f" · about {eta//60}m {eta%60}s remaining"
        print(json.dumps(s) if as_json else text, flush=True)
        if not watch or s["state"] not in ("running", "finalizing"):
            return
        time.sleep(5)
