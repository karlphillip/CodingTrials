"""One writer. Save each reply before grading. No automatic infrastructure retries."""
import fcntl
import time

from bench.score import write_json
from bench.tasks import fingerprint
from engineering import reporting, run
from tools import operations as ops, provenance
from tools.operations import need

from .. import protocol as legacy, runtime, scope, telemetry
from ..core.results import read
from . import attempt, protocol, records, report


def solve(task, m, folder, item, session):
    calls = item["attempts"]
    if "repair_started" in item:
        # Downtime counts against a started repair round. Never reset its budget on resume.
        consumed = time.time() - item["repair_started"]
        need(consumed >= item.get("elapsed_at_save", 0) - 0.1, "Clock moved backwards")
        start = time.monotonic() - max(consumed, item.get("elapsed_at_save", 0))
    while True:
        if not calls or "repair_started" in item and "status" in calls[-1]:
            data = attempt.body(task, m["model"], calls)
            digest = fingerprint(data)
            offset = time.monotonic()-start if calls else 0
            budget = (m["protocol"]["round2"]["deadline_s"] if calls
                      else m["protocol"]["round1"]["timeout_s"])
            remaining = budget - offset
            if remaining <= 0:
                break
            reply = attempt.sample(m, data, remaining)
            calls.append(dict(request_digest=digest, seed=data["seed"], session=session,
                              timeout_s=remaining, offset_s=offset, reply=reply))
            if len(calls) > 1:
                item["elapsed_at_save"] = time.monotonic()-start
            records.persist(folder, item)
        last = calls[-1]
        if "status" not in last:
            grading = time.monotonic()
            attempt.grade(task, last, m["protocol"]["image"])
            last["grade_s"] = time.monotonic()-grading
        if len(calls) == 1:
            item["round1_s"] = last["reply"]["generation_s"] + last["grade_s"]
        if last["status"] == "pass" or len(calls) > 1 and last["status"] == "generation_timeout":
            break
        if "repair_started" not in item:
            item["repair_started"] = time.time()
            start = time.monotonic()
        item["elapsed_at_save"] = time.monotonic()-start
        records.persist(folder, item)
    # A timely answer is graded even if the worker completes after the deadline.
    item.update(complete=True, round2_s=(time.monotonic()-start if "repair_started" in item else None))
    records.persist(folder, item)
    return records.public(item)


def execute(m, folder, resume):
    p = m["protocol"]
    tasks = {t.id: t for t in scope.projects(p["domain"], p["smoke"], p["pack"])}
    if not resume:
        folder.mkdir(parents=True, exist_ok=False)
    with (folder / ".writer").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        if not resume:
            (folder/"answers").mkdir()
            (folder/"sessions").mkdir()
            write_json(folder/"manifest.json", m)
        need(not (folder/"complete.json").exists() and read(folder/"manifest.json") == m,
             "Run already finished or manifest changed")
        saved = records.checkpoints(folder, m)
        rows = [records.public(t) for t in saved if t["complete"]]
        run.save_rows(folder, rows)
        sessions = reporting.read_sessions(folder)
        for key, old in sessions.items():
            if old["state"] == "active":
                write_json(folder/"sessions"/(key+".json"), dict(old, state="interrupted"))
        session = f"{len(sessions)+1:03}"
        path = folder/"sessions"/(session+".json")
        need(not path.exists(), "Duplicate session")
        revision = provenance.revision()
        start = time.monotonic()
        device = telemetry.Device(p["gpu_sampling"], start)
        info = dict(started_utc=run.utc(), initial_rows=len(rows), resumed=resume, revision=revision)

        def stamp(state):
            write_json(path, dict(info, state=state, rows=len(rows), at_utc=run.utc(),
                                  active_s=time.monotonic()-start, gpu=device.data()))

        stamp("active")
        device.begin()
        try:
            for key, _ in p["schedule"][len(rows):]:
                print(f"[{len(rows)+1}/{len(tasks)}] {key}", flush=True)
                item = (saved[-1] if len(rows) < len(saved) else
                        dict(id=key, manifest=fingerprint(m), complete=False, attempts=[]))
                row = solve(tasks[key], m, folder, item, session)
                rows.append(row)
                run.save_rows(folder, rows)
                stamp("active")
                print(row["direct"]["status"], "->", row["assisted"]["status"], flush=True)
            protocol.validate(m)
        except BaseException:
            device.finish()
            stamp("interrupted")
            raise
        device.finish()
        stamp("finished")
        return report.finish(folder, m)


def benchmark(args):
    m, folder, archive = protocol.plan(args)
    p = m["protocol"]
    if args.plan:
        ops.emit(dict(label=m["label"], card=m["card"], model=m["model"], output=str(folder),
                      protocol=m["protocol_id"], requests_sent=0, projects=len(p["schedule"]),
                      transport=ops.route(args.transport), resume=args.resume, effort_only=args.effort_only,
                      **{k: p[k] for k in ("version", "pack", "ranked", "smoke", "repeats", "domain",
                                           "temperature", "round1", "round2", "generation_seeds")}))
        return
    runtime.advertised(args)
    stats = execute(m, folder, args.resume)
    report.archive(folder, archive)
    print(report.lines(stats))
    print("Dashboard", folder/"report.html")
    print("Private archive", archive)
    if args.match:
        page = legacy.comparison_path(folder)
        report.export([args.match, folder], page)
        print("Comparison", page)
