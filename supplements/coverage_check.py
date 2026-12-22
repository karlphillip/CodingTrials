#!/usr/bin/env python3
"""LEB 2.0 project coverage. No model connection, no changes to official runs."""

import argparse
import datetime as dt
import hashlib
import json
import sys
from pathlib import Path

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
ROOT = Path.cwd()
sys.path[:0] = [str(HERE), str(ROOT)]

from bench.tasks import fingerprint
from engineering import evaluate, reporting, tasks
from scenarios import MUTATIONS, PAIRS, build, mutant


PACK = "LEB-2.0-coverage-1.0"
RELEASE = "9b792b091c733d3e8906fa9243bde3a44727a927c7d373a363d8fb1c1a581316"
STAGES = ("direct", "assisted")
SEED = 20261221
# Specific expected wrong answers for the 16 controls, in fixture order.
# Every required build must detect the intended bug in exactly these inputs.
FAILURES = {
    "py11": "01234567", "py12": "01234567", "py13": "01234567", "py14": "01",
    "cp11": "135", "cp12": "012367", "cp13": "01234567", "cp14": "0123",
    "cv11": "012345", "cv12": "012345", "cv13": "012345", "cv14": "0123",
    "cg11": "012345", "cg12": "1357", "cg13": "01234567", "cg14": "012367",
}


def require(ok, msg):
    if not ok:
        raise ValueError(msg)


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def pack_id():
    return fingerprint([sha(HERE / n) for n in ("coverage_check.py", "scenarios.py")])


def timing(folder):
    result = []
    for key, s in sorted(reporting.read_sessions(folder).items()):
        span = (dt.datetime.fromisoformat(s["at_utc"]) -
                dt.datetime.fromisoformat(s["started_utc"])).total_seconds()
        gap = s["active_s"] - span
        result.append(dict(session=key, monotonic_s=s["active_s"], utc_span_s=round(span, 6),
                           difference_s=round(gap, 6), state=s["state"], resumed=s["resumed"]))
    return result


def setup(folder):
    require(evaluate.code_id() == RELEASE, "Use the unmodified LEB 2.0 release")
    manifest, rows, stats = reporting.load(folder)
    p = manifest["protocol"]
    require(p["code"] == RELEASE and p["track"] == "projects" and p["repeats"] == 1
            and not p["smoke"] and p["case_seed"] == SEED and list(STAGES) == p["stages"],
            "Expected the original 2.0 projects track, one trial and seed 20261221")
    suite = tasks.suite("projects", SEED)
    receipt = ROOT / "checks" / "worker.json"
    controls = evaluate.verified(receipt, suite, SEED, p["image"])
    require(controls == p["tasks"], "Run and preflight disagree")
    require({t.id for t in suite} == set(PAIRS) == set(FAILURES) == set(MUTATIONS),
            "Incomplete scenario registry")
    tests = {}
    submissions = {}
    descriptors = {}
    outcomes = {}
    errors = 0
    by_id = {r["id"]: r for r in rows}
    for t, info in zip(suite, controls):
        k = t.id
        r = by_id[k]
        new, names = build(t)
        tests[k] = (new, names)
        descriptors[k] = dict(names=names, inputs=fingerprint(new.cases), targets=fingerprint(new.expected),
                              fault=MUTATIONS[k][0], negative=fingerprint(mutant(t)), modes=t.modes)
        nominal = set(range(t.dev, len(t.cases))) - set(info["baseline_failed"])
        outcomes[k] = dict(domain=t.domain, language=t.lang, selected=r["selected"])
        for stage, choice in (("direct", "direct"), ("assisted", r["selected"])):
            saved = read(folder / "answers" / f"{k}-1-{choice}.json")["reply"]
            failure = saved["failure"]
            files = None if failure else t.parse(saved["content"])
            require(fingerprint(files) == r[stage]["source_digest"], k + " source mismatch")
            if stage == "assisted":
                diff = (folder / "patches" / f"{k}-1.diff").read_text(encoding="utf-8")
                require(diff == t.change(files), k + " patch mismatch")
            submissions[k, stage] = files, failure
            broken = set(r[stage]["failed_cases"])
            outcomes[k][stage] = dict(original_solved=r[stage]["solved"],
                                      source=r[stage]["source_digest"],
                                      previously_working_lost=len(nominal & broken))
        for request in r["requests"].values():
            served = request.get("served_model")
            require(not served or served == manifest["model"], k + " model identity mismatch")
            errors += int(not served)
    meta = dict(pack=PACK, pack_id=pack_id(), suite_digest=fingerprint(descriptors),
                release_code=RELEASE, protocol=manifest["protocol_id"], image=p["image"],
                receipt_file_sha256=sha(receipt), receipt_body_digest=read(receipt)["digest"],
                run=manifest["label"], model=manifest["model"],
                completion=read(folder / "complete.json")["digest"],
                missing_served_ids=errors,
                scope="Supplemental diagnostics only. Official scores are unchanged.",
                original_scores={s: stats[s]["score"] for s in STAGES},
                original_clocks=timing(folder), cases=128, pairs=64,
                tasks=outcomes, scenarios=descriptors)
    return meta, tests, submissions


def grade(job, files, failure, runner):
    task, names = job
    g = evaluate.batch(task, files, runner, "hidden", failure)
    return dict(status=g["status"], passed=len(names) - len(g["failed"]),
                failed=[names[i] for i in g["failed"]],
                builds={m: dict(status=b["status"], failed=[names[i] for i in b["failed"]])
                        for m, b in g["builds"].items()})


def validate_controls(k, item, controls):
    for kind in ("reference", "mutant"):
        actual = controls[kind]
        expected = [item["names"][int(i)] for i in FAILURES[k]] if kind == "mutant" else []
        verdict = "wrong_answer" if expected else "pass"
        require(actual["status"] == verdict and actual["failed"] == expected
                and actual["passed"] == 8 - len(expected)
                and set(actual["builds"]) == set(item["modes"])
                and all(b["failed"] == expected and b["status"] == verdict
                        for b in actual["builds"].values()),
                f"Invalid {k} {kind} control. Expected {expected}, saw {actual}")


def control_phase(meta, tests, runner):
    results = {}
    for k, job in tests.items():
        t, _ = job
        check = {"reference": grade(job, t.correct, None, runner),
                 "mutant": grade(job, mutant(t), None, runner)}
        validate_controls(k, meta["scenarios"][k], check)
        results[k] = check
        print(f"Controls {k} OK", file=sys.stderr, flush=True)
    return results


def summarize(meta, stage):
    results = meta["tasks"]
    solved = sorted(k for k, r in results.items() if r[stage]["original_solved"])
    lost = [k for k in solved if results[k][stage]["extra"]["status"] != "pass"]
    by_domain = {}
    for domain in sorted({r["domain"] for r in results.values()}):
        group = [k for k in solved if results[k]["domain"] == domain]
        by_domain[domain] = dict(original_passes=len(group),
                                 retained=sum(k not in lost for k in group))
    return dict(original_projects_passed=len(solved), retained=len(solved) - len(lost),
                additional_misses=lost, by_domain=by_domain,
                extra_cases_passed=sum(r[stage]["extra"]["passed"] for r in results.values()),
                extra_cases_total=128,
                originally_working_cases_lost=sum(r[stage]["previously_working_lost"]
                                                 for r in results.values()))


def replay(folder, ready):
    meta, tests, sources = ready
    image = evaluate.image_id()
    require(image == meta["image"], "Installed worker differs from the original run")

    def docker(packet):
        return evaluate.docker(packet, image)

    controls = control_phase(meta, tests, docker)
    for k, job in tests.items():
        record = meta["tasks"][k]
        record["direct"]["extra"] = grade(job, *sources[k, "direct"], docker)
        if record["selected"] == "direct":
            record["assisted"]["extra"] = record["direct"]["extra"]
        else:
            record["assisted"]["extra"] = grade(job, *sources[k, "assisted"], docker)
        print(f"Saved answers {k} evaluated", file=sys.stderr, flush=True)
    require(evaluate.code_id() == RELEASE and pack_id() == meta["pack_id"]
            and sha(ROOT / "checks" / "worker.json") == meta["receipt_file_sha256"],
            "Source or receipt changed during replay")
    reporting.load(folder)
    require(read(folder / "complete.json")["digest"] == meta["completion"],
            "Original run changed during replay")
    meta["controls"] = controls
    meta["summary"] = {s: summarize(meta, s) for s in STAGES}
    meta["state"] = "finished"
    return dict(meta, digest=fingerprint(meta))


def checked_report(path):
    obj = read(path)
    digest = obj.pop("digest")
    require(digest == fingerprint(obj) and obj["state"] == "finished"
            and obj["pack_id"] == pack_id() and obj["pack"] == PACK
            and obj["release_code"] == RELEASE, "Changed or incompatible coverage report")
    require(obj["suite_digest"] == fingerprint(obj["scenarios"]) and
            set(obj["tasks"]) == set(obj["scenarios"]) == set(obj["controls"]) == set(PAIRS),
            "Incomplete coverage report")
    for k, item in obj["scenarios"].items():
        validate_controls(k, item, obj["controls"][k])
        for stage in STAGES:
            result = obj["tasks"][k][stage]["extra"]
            failed = result["failed"]
            builds = result["builds"]
            require(len(failed) == len(set(failed)) and set(failed) <= set(item["names"])
                    and result["passed"] == 8 - len(failed)
                    and (result["status"] == "pass") == (not failed), k + " inconsistent case counts")
            if builds:
                require(set(builds) == set(item["modes"]) and
                        set(failed) == {n for b in builds.values() for n in b["failed"]},
                        k + " inconsistent builds")
            else:
                require(result["status"] in ("format_error", "truncated", "generation_timeout")
                        and len(failed) == 8, k + " missing builds")
    require(obj["summary"] == {s: summarize(obj, s) for s in STAGES}, "Summary mismatch")
    return obj


def compare(a, b):
    for key in ("pack_id", "suite_digest", "release_code", "protocol", "image"):
        require(a[key] == b[key], "Mismatched " + key)
    require(a["completion"] != b["completion"], "Same run on both sides")
    result = dict(scope="Diagnostic comparison only. No ranking or change to official scores.",
                  A=a["model"], B=b["model"], protocol=a["protocol"], suite_digest=a["suite_digest"],
                  A_run=a["completion"], B_run=b["completion"])
    for stage in STAGES:
        common = sorted(k for k in PAIRS if all(x["tasks"][k][stage]["original_solved"] for x in (a, b)))
        def retained(x):
            return {k for k in common if x["tasks"][k][stage]["extra"]["status"] == "pass"}
        left, right = retained(a), retained(b)
        result[stage] = dict(common_original_passes=common, both_retained=sorted(left & right),
                             A_only_retained=sorted(left - right), B_only_retained=sorted(right - left),
                             neither_retained=sorted(set(common) - left - right))
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="action", required=True)
    for title in ("check", "replay"):
        cmd = sub.add_parser(title)
        cmd.add_argument("folder", type=Path)
        if title == "replay":
            cmd.add_argument("--out", type=Path, required=True)
    pair = sub.add_parser("compare")
    pair.add_argument("a", type=Path)
    pair.add_argument("b", type=Path)
    args = parser.parse_args()
    if args.action == "compare":
        val = compare(checked_report(args.a), checked_report(args.b))
    else:
        ready = setup(args.folder)
        if args.action == "check":
            val = {k: v for k, v in ready[0].items() if k not in ("tasks", "scenarios")}
            val["state"] = "validated_without_replay"
        else:
            dest = args.out.resolve()
            require(not dest.exists() and dest.parent.is_dir(), "Use a fresh output in an existing directory")
            require(not any(dest.is_relative_to(p.resolve()) for p in (args.folder, ROOT, HERE)),
                    "Write outside the benchmark, add-on and original run")
            report = replay(args.folder, ready)
            with dest.open("x", encoding="utf-8") as output:
                json.dump(report, output, allow_nan=False, indent=2)
                output.write("\n")
            checked_report(dest)
            val = dict(saved=str(dest), digest=report["digest"], summary=report["summary"])
    print(json.dumps(val, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
