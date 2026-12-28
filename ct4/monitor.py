"""Read-only checkpoint snapshots. No Docker, network, answers or automatic recovery."""

import json
import time

from engineering import reporting
from tools.operations import need
from v3 import results as evidence
from . import protocol, report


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


def snapshot(folder):
    m = evidence.read(folder / "manifest.json")
    protocol.validate(m, reading=True)
    order = m["protocol"]["schedule"]
    complete = (folder / "complete.json").is_file()
    if complete:
        _, rows, _ = report.load(folder)
    else:
        rows = evidence.rows_from(folder)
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
    elapsed = sum(r["clock"]["end_s"] - r["clock"]["start_s"] for r in rows)
    eta = elapsed * (len(order)-count) / count if count and state == "running" else None
    return dict(state=state, session=key, recorded_state=last.get("state"), writer_locked=held,
                saved=count, total=len(order), last_update_utc=last.get("at_utc"),
                next_unsaved=order[count] if count < len(order) else None,
                estimated_remaining_s=round(eta) if eta is not None else None, verified=complete)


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
