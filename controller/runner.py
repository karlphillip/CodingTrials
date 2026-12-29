"""Only the explicit, validated schedule can reach the model and Docker worker."""

import time

from bench.score import write_json
from bench.tasks import fingerprint
from engineering import reporting, run
from tools import operations as ops
from tools.operations import need

from .core import results as evidence
from .core import runner as worker
from . import dashboard, diagnostics, protocol, report, runtime, scope, seeds, telemetry


def prepare(folder, manifest, resume):
    if not resume:
        for name in ("answers", "decisions", "patches", "sessions", "development"):
            (folder / name).mkdir()
        write_json(folder / "manifest.json", manifest)
        run.save_rows(folder, [])
        return []
    need(not (folder / "complete.json").exists(), "Already complete")
    need(evidence.read(folder / "manifest.json") == manifest, "Resume configuration differs")
    rows = report.checked_rows(folder, manifest, complete=False)
    for key, old in reporting.read_sessions(folder).items():
        if old["state"] == "active":
            ends = [r["clock"]["end_s"] for r in rows if r["clock"]["session"] == key]
            old.update(state="interrupted", active_s=max([old["active_s"], *ends]))
            write_json(folder / "sessions" / (key + ".json"), old)
    return rows


def execute(manifest, folder, resume=False):
    import fcntl  # The controller runs on Unix, including WSL via controller.cmd.
    items = {t.id: t for t in protocol.validate(manifest)}
    if not resume:
        folder.mkdir(parents=True, exist_ok=False)
    with (folder / ".writer").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        rows = prepare(folder, manifest, resume)
        p = manifest["protocol"]
        order = p["schedule"]
        start = time.monotonic()
        key = f"{len(reporting.read_sessions(folder))+1:03}"
        path = folder / "sessions" / (key + ".json")
        need(not path.exists(), "Duplicate session")
        sampler = telemetry.Device if p.get("telemetry") else worker.Memory
        memory = sampler(p["gpu_sampling"], start)
        info = dict(started_utc=run.utc(), resumed=resume, initial_rows=len(rows))

        def stamp(state):
            write_json(path, dict(info, state=state, rows=len(rows), at_utc=run.utc(),
                                  active_s=round(time.monotonic()-start, 6), gpu=memory.data()))

        stamp("active")
        memory.begin()
        try:
            for task_id, n in order[len(rows):]:
                print(f"[{len(rows)+1}/{len(order)}] {task_id} trial {n}", end=" ", flush=True)
                begin = time.monotonic()
                cost = dict(request_s=0.0, requests=0)
                # A crash can leave a reply before its trial row was saved.
                if resume:
                    for stage in ("direct", "repair"):
                        saved = folder / "answers" / f"{task_id}-{n}-{stage}.json"
                        if saved.exists():
                            seeds.verify(p, task_id, n, stage, evidence.read(saved)["reply"])
                with diagnostics.observe(manifest, task_id, n):
                    row = worker.trial(items[task_id], n, manifest, folder, cost)
                row["clock"] = dict(session=key, start_s=round(begin-start, 6),
                                    end_s=round(time.monotonic()-start, 6),
                                    fresh_calls=cost["requests"],
                                    fresh_generation_s=round(cost["request_s"], 6))
                row["row_digest"] = fingerprint(row)
                rows.append(row)
                run.save_rows(folder, rows)
                stamp("active")
                print(row["direct"]["status"], "->", row["assisted"]["status"], flush=True)
            protocol.validate(manifest)
        except BaseException:
            memory.finish()
            stamp("interrupted")
            raise
        memory.finish()
        stamp("finished")
        return report.finish(folder, manifest)


def benchmark(args):
    m, folder, archive = protocol.plan(args)
    p = m["protocol"]
    if args.plan:
        n = len(p["schedule"])
        ops.emit(dict(generation_seeds=p["generation_seeds"], difficulty=p.get("difficulty"), max_tokens=p["max_tokens"], timeout_s=p["timeout_s"],
                      study=p.get("study"), project=p.get("project"), telemetry=p.get("telemetry"),
                      ranked=not p["smoke"] and "study" not in p, version=p["version"], pack=p["pack"], domain=p["domain"],
                      protocol=m["protocol_id"], label=m["label"], model=m["model"],
                      context=p["context"], transport=ops.route(args.transport), smoke=p["smoke"],
                      projects=len(p["tasks"]), trials=p["repeats"], direct_budget=n,
                      repair_budget=n, requests_sent=0, output=str(folder),
                      comparison=str(protocol.comparison_path(folder)) if args.match else None))
        return
    runtime.advertised(args)
    print(f"CodingTrials v4 · {p['pack']} · {scope.title(p['domain'], args.profile)} · "
          f"{len(p['tasks'])} projects")
    stats = execute(m, folder, args.resume)
    print(report.lines(m, stats))
    report.archive(folder, archive)
    print("Dashboard", folder / "report.html")
    print("Dashboard data", folder / "dashboard.json")
    print("Private archive", archive)
    if args.match:
        page = protocol.comparison_path(folder)
        try:
            dashboard.export([args.match, folder], page)
        except (OSError, ValueError, KeyError, TypeError) as exc:
            raise RuntimeError(f"Run complete. Separate comparison export failed. {exc}") from exc
        print("Comparison dashboard", page)
        print("Comparison data", page.with_suffix(".json"))
