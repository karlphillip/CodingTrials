"""Read-only Challenge 4 diagnostics. Archived code runs only in the original Docker worker."""
from collections import Counter
from dataclasses import replace
import json

from bench.tasks import fingerprint
from domains.cpp.supplemental import PAIRS as CPP
from domains.graphics.supplemental import PAIRS as GRAPHICS
from domains.python.supplemental import PAIRS as PYTHON
from domains.vision.supplemental import PAIRS as VISION
from engineering import evaluate
from tools import operations
from tools.operations import need

from . import collection, frontier
from .rounds import records, report

PAIRS = PYTHON | CPP | VISION | GRAPHICS


def probes():
    """Check all authored answers and confirm the defect is invisible on all 28 old rows."""
    originals = {t.id: t for t in frontier.suite()}
    need(len(PAIRS) == 16 and all(len(group) == 4 for group in (PYTHON, CPP, VISION, GRAPHICS)),
         "Expected four diagnostic pairs per domain")
    tasks = {}
    for key, (oracle, defect, a, b) in PAIRS.items():
        t = originals[key]
        need(all(defect(row.copy()) == row for row, in t.cases), key + " defect affects a scored row")
        need(a[0] != b[0] and defect(a[0].copy()) == b[0] == defect(b[0].copy()),
             key + " invalid counterexample")
        for (row, want), (_, other) in ((a, b), (b, a)):
            line = " ".join(map(str, [len(want), *want]))
            need((row,) not in t.cases and oracle(row.copy()) == want and
                 evaluate.match(t, line, want) and not evaluate.match(t, line, other),
                 key + " repeated or indistinguishable case")
        tasks[key] = replace(t, dev=0, cases=[(a[0],), (b[0],)], expected=[a[1], b[1]])
    return tasks


def check_controls(t, worker):
    """Keep the original targets when the faulty input adapter runs the reference."""
    defect = PAIRS[t.id][1]
    faulty = replace(t, cases=[(defect(row.copy()),) for row, in t.cases])
    for task, files, bad in ((t, t.correct, []), (t, t.controls["alternate"], []),
                             (faulty, t.correct, [0])):
        result = evaluate.batch(task, files, worker, "hidden")
        need(all(item["failed"] == bad and item["status"] == ("wrong_answer" if bad else "pass")
                 for item in result["builds"].values()), t.id + " failed supplemental controls")


def outcomes(items):
    for item in items:
        calls = item["attempts"]
        withheld = [c["hidden"] for c in calls if c["development"]["status"] == "pass"]
        yield dict(id=item["id"], first=calls[0]["status"], final=calls[-1]["status"],
                   first_repair=len(calls) > 1 and calls[1]["status"] == "pass",
                   development_passes=len(withheld),
                   withheld_rejections=sum(h["status"] != "pass" for h in withheld))


def run(folder=None, *, controls=False, replay=False):
    need(not replay or folder, "Replay requires a completed Challenge 4 folder")
    tasks = probes()
    result = dict(audit="challenge-4-supplemental-v1", ranked=False, projects=len(tasks),
                  cases=2*len(tasks), cases_digest=fingerprint(
                      {k: [t.cases, t.expected, t.modes, t.floating] for k, t in tasks.items()}),
                  controls_verified=0)
    if folder:
        m, _, _ = report.load(folder)
        p = m["protocol"]
        need(p["pack"] == frontier.PACK and p["ranked"], "Choose a full ranked Challenge 4 run")
        items = records.checkpoints(folder, m, complete=True)
        stats = list(outcomes(items))
        result.update(protocol=m["protocol_id"], manifest=fingerprint(m), outcomes=stats,
                      first_status=dict(Counter(r["first"] for r in stats)),
                      development_passes=sum(r["development_passes"] for r in stats),
                      withheld_rejections=sum(r["withheld_rejections"] for r in stats))
    if controls or replay:
        operations.linux_engine()
        image = evaluate.image_id()
        if replay:
            need(image == p["image"], "Replay requires the run's exact worker image")
        collection.verify(image, frontier.PACK)

        def worker(job):
            return evaluate.docker(job, image)

        for task in tasks.values():
            check_controls(task, worker)
        result.update(image=image, controls_verified=len(tasks))
    if replay:
        # Only the selected, strictly passing answer is eligible. Emit no answers or worker output.
        by_id = {item["id"]: item["attempts"][-1] for item in items}
        replayed = {}
        for key, task in tasks.items():
            call = by_id[key]
            if call["status"] != "pass":
                replayed[key] = dict(status="unsolved")
                continue
            files = task.parse(call["reply"]["content"])
            need(files, "Missing passing submission for " + key)
            grade = evaluate.batch(task, files, worker, "hidden")
            replayed[key] = dict(status=grade["status"], failed=["AB"[i] for i in grade["failed"]],
                                 builds={k: v["status"] for k, v in grade["builds"].items()})
        result["replay"] = replayed
    return result


def command(args):
    if args.out:
        need(args.out.suffix == ".json" and not args.out.exists() and not args.out.is_symlink()
             and not (args.folder and args.out.resolve().is_relative_to(args.folder.resolve())),
             "Choose a fresh .json outside the evidence folder")
    data = run(args.folder, controls=args.controls, replay=args.replay)
    if args.out:
        with args.out.open("x", encoding="utf-8") as f:
            json.dump(data, f, indent=2, allow_nan=False)
            f.write("\n")
    operations.emit(data)
