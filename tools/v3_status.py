"""Read-only dashboard for v3 checkpoints. Do not import this from the runner."""

import json
import math
import shutil
import subprocess
import sys
import time
from collections import Counter
from datetime import datetime, timedelta, timezone

from bench.tasks import DOMAINS, fingerprint
from engineering import reporting, run
from tools.operations import need
from v3 import protocol, results

STALE_SECONDS = 15 * 60


def choose_folder(root):
    """Choose once. Never follow a different run just because its mtime changed."""
    candidates = []
    for folder in sorted(root.glob("*")):
        if folder.is_symlink() or not (folder / "manifest.json").is_file():
            continue
        stamps = sorted((folder / "sessions").glob("[0-9]*.json"))
        if stamps:
            latest = stamps[-1]
            active = not (folder / "complete.json").exists() and results.read(latest)["state"] == "active"
            candidates.append((active, latest.stat().st_mtime_ns, folder))
    need(candidates, "No v3 sessions found. Supply the path to a v3 run folder.")
    active = [str(path) for live, _, path in candidates if live]
    need(len(active) <= 1, "Several runs report active. Specify a folder: " + ", ".join(active))
    return max(candidates)[2]


def checkpoint(folder, manifest, schedule):
    # The runner replaces results.jsonl just before replacing the session JSON.
    # Retry that short window. A persistent inconsistency is never a partial score.
    for attempt in range(4):
        try:
            sessions = reporting.read_sessions(folder)
            need(sessions, "No session checkpoint yet.")
            rows = results.rows_from(folder)
            latest = sessions[max(sessions)]
            need(latest["rows"] == len(rows), "Session and trials disagree. Check the controller log.")
            break
        except (FileNotFoundError, ValueError):
            if attempt == 3:
                raise
            time.sleep(0.1)
    need(results.read(folder / "manifest.json") == manifest, "Run manifest changed while watching.")
    need([(r["id"], r["trial"]) for r in rows] == schedule[:len(rows)], "Wrong trial order.")
    for row in rows:
        digest = fingerprint({k: v for k, v in row.items() if k != "row_digest"})
        need(digest == row["row_digest"], "Changed trial record.")
    state = latest["state"]
    need(state in ("active", "interrupted", "finished"), "Unknown session state.")
    need(0 <= latest["initial_rows"] <= len(rows), "Invalid session progress.")
    if (folder / "complete.json").exists():
        # A completion marker may appear between the last two reads.
        verified, full_rows, _ = results.load(folder)
        need(verified == manifest, "Completed run changed while watching.")
        return reporting.read_sessions(folder), full_rows, "complete"
    if state == "finished":
        need(len(rows) == len(schedule), "Finished session has missing trials.")
        # The runner stamps 'finished' before building the reports and completion digest.
        state = "finalizing"
    return sessions, rows, state


def gpu_now(device):
    """Optional monitor-host telemetry. Never persist it in the benchmark."""
    tool = shutil.which("nvidia-smi") or shutil.which("nvidia-smi.exe")
    if not tool or not str(device).isdecimal():
        return None
    fields = ("used_mib", "total_mib", "utilization_pct", "temperature_c", "power_w")
    try:
        proc = subprocess.run(
            [tool, "-i", str(device),
             "--query-gpu=memory.used,memory.total,utilization.gpu,temperature.gpu,power.draw",
             "--format=csv,noheader,nounits"],
            check=True, capture_output=True, text=True, timeout=3,
        )
        values = proc.stdout.strip().split(",")
        if len(values) != len(fields):
            return None
    except (OSError, subprocess.SubprocessError, UnicodeError):
        return None
    sample = {}
    for key, raw in zip(fields, values):
        try:
            value = float(raw)
        except ValueError:  # N/A and [Not Supported] on some devices
            continue
        if math.isfinite(value) and value >= 0:
            sample[key] = value
    return sample or None


def counts(rows):
    return dict(trials=len(rows), **{
        stage: sum(row[stage]["solved"] for row in rows) for stage in results.STAGES
    })


def snapshot(manifest, schedule, sessions, rows, state, live_gpu):
    key = max(sessions)
    session = sessions[key]
    done, total = len(rows), len(schedule)
    stamp = datetime.fromisoformat(session["at_utc"])
    age = max(0, int((datetime.now(timezone.utc) - stamp).total_seconds()))
    stale = state in ("active", "finalizing") and age >= STALE_SECONDS
    # Use only the current session's monotonic clock, excluding earlier downtime.
    fresh = done - session["initial_rows"]
    pace = session["active_s"] / fresh if fresh else None
    eta = None
    finish = None
    if state == "active" and not stale and pace and done < total:
        eta = round(pace * (total - done))
        finish = (stamp + timedelta(seconds=eta)).astimezone(timezone.utc).isoformat(timespec="seconds")
    projects = {t["id"]: t["domain"] for t in manifest["protocol"]["tasks"]}
    domains = {d: counts([r for r in rows if projects[r["id"]] == d]) for d in DOMAINS}
    requests = [q for row in rows for q in row["requests"].values()]
    seconds = sum(q["generation_s"] for q in requests)
    tokens = [q.get("completion_tokens") for q in requests]
    completion = sum(tokens) if tokens and all(type(t) is int for t in tokens) else None
    samples = [v for s in sessions.values() for v in s["gpu"]["samples"]]
    gpu = session["gpu"]
    live = None
    if live_gpu and state == "active" and manifest["protocol"]["gpu_sampling"] != "off":
        live = gpu_now(gpu["device"])
    return dict(
        label=manifest["label"], model=manifest["model"], session=key, state=state,
        updated_utc=session["at_utc"], age_s=age, stale=stale,
        completed=done, total=total, percent=round(100 * done / total, 1),
        next_trial=schedule[done] if done < total else None,
        session_s_per_trial=round(pace, 2) if pace is not None else None,
        active_s=round(sum(s["active_s"] for s in sessions.values()), 2),
        eta_s_at_update=eta, estimated_finish_utc=finish, overall=counts(rows), domains=domains,
        failures={stage: dict(Counter(r[stage]["status"] for r in rows if not r[stage]["solved"]))
                  for stage in results.STAGES},
        repairs=dict(attempted=sum("repair" in r["requests"] for r in rows),
                     accepted=sum(r["selected"] == "repair" for r in rows),
                     fixed=sum(not r["direct"]["solved"] and r["assisted"]["solved"] for r in rows)),
        requests=len(requests), completion_tokens=completion, request_s=round(seconds, 3),
        tokens_per_request_s=round(completion / seconds, 2) if completion is not None and seconds else None,
        gpu=dict(device=gpu["device"], live=live, reason=gpu["reason"],
                 samples=len(samples), peak_mib=max((s[1] for s in samples), default=None),
                 last_mib=samples[-1][1] if samples else None,
                 total_mib=samples[-1][2] if samples else None),
    )


def duration(seconds):
    if seconds is None:
        return "--"
    minutes, s = divmod(round(seconds), 60)
    hours, m = divmod(minutes, 60)
    return f"{hours:02}:{m:02}:{s:02}"


def rate(group, stage):
    n, passed = group["trials"], group[stage]
    return f"{passed}/{n}  {100 * passed / n:5.1f}%" if n else "--"


def number(value):
    if isinstance(value, int):
        return f"{value:,}"
    return f"{value:g}" if value is not None else "--"


def render(data):
    state = data["state"]
    done, total = data["completed"], data["total"]
    bars = 30 * done // total
    progress = "[" + "#" * bars + "-" * (30 - bars) + "]"
    name = f'{data["label"]}  {data["model"]}'
    name = "".join(c if c.isprintable() else "?" for c in name)
    lines = [
        f"CodingTrials v3   {state.upper()}   Session {data['session']}",
        name,
        f"{progress}  {done}/{total} ({data['percent']:.1f}%)  {total - done} left",
        f"Checkpoint {data['updated_utc']}  ({duration(data['age_s'])} ago)",
        f"Active {duration(data['active_s'])}  Session {number(data['session_s_per_trial'])} s/trial",
    ]
    if data["estimated_finish_utc"]:
        lines.append(f"Est. finish {data['estimated_finish_utc']}"
                     f"  ({duration(data['eta_s_at_update'])} left at checkpoint)")
    if data["stale"]:
        lines.append("No checkpoint for 15+ minutes. Check the controller log before resuming.")
    if state == "finalizing":
        lines.append("Waiting for complete.json and report verification.")
    if data["next_trial"]:
        task, trial = data["next_trial"]
        lines.append(f"Next scheduled trial   {task}  (repeat {trial})")
    lines.extend(["", "Verified results" if state == "complete" else "Provisional results by completed trial",
                  f"{'Domain':<14}{'Direct':>18}{'Assisted':>18}"])
    for domain, group in [*data["domains"].items(), ("Overall", data["overall"])]:
        lines.append(f"{domain:<14}{rate(group, 'direct'):>18}{rate(group, 'assisted'):>18}")
    repairs = data["repairs"]
    lines.extend(["", f"Repairs   {repairs['attempted']} attempted   {repairs['accepted']} accepted"
                      f"   {repairs['fixed']} fixed"])
    for stage, issues in data["failures"].items():
        details = ", ".join(f"{n} {k}" for k, n in sorted(issues.items()))
        lines.append(f"{stage.title()} failures   {details or 'none'}")
    lines.append(f"{data['requests']} requests   {number(data['completion_tokens'])} completion tokens"
                 f"   {number(data['tokens_per_request_s'])} tokens/s")
    gpu = data["gpu"]
    if gpu["samples"]:
        lines.append(f"Saved VRAM   {gpu['last_mib']}/{gpu['total_mib']} MiB last"
                     f"   {gpu['peak_mib']} MiB peak   {gpu['samples']} samples")
    else:
        lines.append(f"Saved VRAM   {gpu['reason'] or 'no samples'}")
    if gpu["live"]:
        sample = gpu["live"]
        lines.append(f"Local GPU {gpu['device']}   {number(sample.get('used_mib'))}/"
                     f"{number(sample.get('total_mib'))} MiB   {number(sample.get('utilization_pct'))}%"
                     f" load   {number(sample.get('temperature_c'))} C   {number(sample.get('power_w'))} W")
    return "\n".join(lines)


def main(args):
    need(1 <= args.interval <= 3600, "--interval must be 1 to 3600 seconds.")
    try:
        folder = args.folder if args.folder else choose_folder(protocol.RUNS)
        manifest = results.read(folder / "manifest.json")
        protocol.validate_manifest(manifest)
        schedule = run.schedule(manifest)
        clear = args.watch and not args.json and sys.stdout.isatty()
        while True:
            sessions, rows, state = checkpoint(folder, manifest, schedule)
            data = snapshot(manifest, schedule, sessions, rows, state, not args.no_gpu)
            if args.json:
                print(json.dumps(data, allow_nan=False), flush=True)
            else:
                print(("\x1b[H\x1b[J" if clear else "") + render(data), flush=True)
            if not args.watch or state in ("interrupted", "complete"):
                return 0
            time.sleep(args.interval)
    except KeyboardInterrupt:
        return 0
    except (AttributeError, IndexError, KeyError, TypeError) as error:
        raise ValueError(f"Invalid v3 checkpoint ({error}).") from error
