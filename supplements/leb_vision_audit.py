#!/usr/bin/env python3
"""Read-only supplement for completed LEB 2.0 projects runs. No model calls.

Invoke from the verified LEB checkout. For example
python3 -I -B /path/to/leb_vision_audit.py runs/model-a-projects
Add --replay to send the reference controls and saved candidates to the existing
Docker worker. All evaluation stays outside the official scoring protocol.
"""

import argparse
import datetime as dt
import hashlib
import json
import random
import sys
from dataclasses import replace
from pathlib import Path

sys.dont_write_bytecode = True
CODE = "9b792b091c733d3e8906fa9243bde3a44727a927c7d373a363d8fb1c1a581316"
VERSION = "vision-posthoc-1"
KEYS = ("cv11", "cv14")


def require(ok, message):
    if not ok:
        raise ValueError(message)


def mask_case(components, width=6, height=5, pad=0, minimum=1):
    """Emit pixels and independently specified components in first-pixel order.

    All red pixels are strictly interior. Every other visible pixel has zero
    alpha. Closing contains every original mark, and the final validity mask
    removes every new mark. Boxes and areas therefore follow from the sets.
    """
    seen = set()
    expected = []
    for group in sorted(components, key=lambda g: min((y, x) for x, y in g)):
        require(all(0 < x < width - 1 and 0 < y < height - 1 for x, y in group),
                "An edge mark would change the zero-border behavior")
        require(all(max(abs(x - u), abs(y - v)) > 1 for x, y in group for u, v in seen),
                "Components touch")
        seen.update(group)
        if len(group) >= minimum:
            xs, ys = zip(*group)
            expected.extend([min(xs), min(ys), max(xs) + 1, max(ys) + 1, len(group)])
    pixels = []
    for y in range(height):
        for x in range(width + pad):
            pixels.extend([0, 0, 200, 255] if x >= width or (x, y) in seen else [0, 0, 0, 0])
    return (width, height, width + pad, 150, minimum, pixels), expected


def fixtures():
    point = {(2, 1)}
    elbow = {(4, 1), (4, 2), (4, 3), (3, 3), (2, 3), (1, 3)}
    order = [point, elbow]
    offset = [{(x + 2, y + 1) for x, y in group} for group in order]
    wide = [{(3, 1), (3, 2)}, {(6, 1), (6, 2), (6, 3), (6, 4)} |
            {(i, 4) for i in range(1, 6)}]
    masks = [
        ("scan_order", *mask_case(order)),
        ("offset_and_pitch", *mask_case(offset, 9, 7, pad=3)),
        ("two_large_regions", *mask_case(wide, 8, 6, pad=1, minimum=2)),
        ("filter_small", *mask_case(order, minimum=2)),
        ("left_to_right", *mask_case([{(1, 2)}, {(4, 2)}])),
        ("row_before_column", *mask_case([{(4, 1)}, {(1, 3)}], pad=2)),
    ]
    # Each tuple contains (name, solve arguments, expected packed IDs).
    # All focal lengths, translations and source depths are small integers.
    depth = [
        ("x_half", ([2, 1, 2, 3, 1, 0, 0, -1, 0, -2, 0, 4],), [-1, 1]),
        ("y_half_padded", ([1, 2, 2, 1, 3, 0, 0, 0, -1, -2, 0, 77, 4, 77],), [-1, 1]),
        ("different_focal", ([3, 1, 3, 5, 1, 0, 0, -1, 0, -1, 0, 0, 3],), [-1, 2, -1]),
        ("nonzero_center", ([3, 1, 3, 9, 1, 2, 0, 1, 0, -3, 5, 0, 0],), [-1, -1, 0]),
        ("below_half", ([2, 1, 2, 3, 1, 0, 0, -1, 0, -1, 0, 4],), [1, -1]),
        ("above_half", ([2, 1, 2, 3, 1, 0, 0, -1, 0, -2, 0, 5],), [-1, 1]),
    ]
    return {"cv11": masks, "cv14": depth}


def cases_for(t, cases, data):
    _, _, oracle = data.SPECS[t.id](random.Random(0))
    arguments, targets = [], []
    for name, args, expected in cases:
        require(oracle(*args) == expected, f"{t.id} target disagrees with host oracle on {name}")
        require(all(json.dumps(args) != json.dumps(c) for c in t.cases),
                f"{name} already occurs in the scored set")
        arguments.append(args)
        targets.append(expected)
    return replace(t, dev=0, cases=arguments, expected=targets)


def check_run(root, folder, mod):
    data, evaluate, reporting, tasks, fingerprint = mod
    require(evaluate.code_id() == CODE, "Use the unmodified LEB 2.0 release")
    manifest, rows, summary = reporting.load(folder)
    p = manifest["protocol"]
    require(p["track"] == "projects" and not p["smoke"] and p["repeats"] == 1
            and p["case_seed"] == 20261221 and p["code"] == CODE,
            "Expected one complete LEB 2.0 projects trial with the original seed")
    suite = tasks.suite("projects", p["case_seed"])
    controls = evaluate.verified(root / "checks" / "worker.json", suite, p["case_seed"], p["image"])
    require(p["tasks"] == controls, "The run does not match the preflight controls")
    lookup = {t.id: t for t in suite}
    sources = {}
    loss = {}
    for row in rows:
        key = row["id"]
        task = lookup[key]
        reply = json.loads((folder / "answers" / f"{key}-1-{row['selected']}.json").read_text())["reply"]
        files = None if reply["failure"] else task.parse(reply["content"])
        require(fingerprint(files) == row["assisted"]["source_digest"], "Changed source")
        require((folder / "patches" / f"{key}-1.diff").read_text() == task.change(files),
                f"{key} patch disagrees with selected response")
        sources[key] = (files, reply["failure"])
        base = next(c for c in controls if c["id"] == key)
        nominal = set(range(task.dev, len(task.cases))) - set(base["baseline_failed"])
        count = len(nominal.intersection(row["assisted"]["failed_cases"]))
        if count:
            loss[key] = count
    times = []
    for name, s in reporting.read_sessions(folder).items():
        span = (dt.datetime.fromisoformat(s["at_utc"]) -
                dt.datetime.fromisoformat(s["started_utc"])).total_seconds()
        times.append(dict(session=name, active_s=s["active_s"], utc_span_s=round(span, 6),
                          active_minus_utc_s=round(s["active_s"] - span, 6)))
    output = dict(audit=VERSION, purpose="post-hoc diagnostics only, no score changes",
                  model=manifest["model"], run=manifest["label"], protocol=manifest["protocol_id"],
                  completion=json.loads((folder / "complete.json").read_text())["digest"],
                  image=p["image"], direct=summary["direct"]["score"],
                  assisted=summary["assisted"]["score"], lost_held_out_by_project=loss,
                  clocks=times, scored_cv11_multi_output=sum(len(x) > 5 for x in lookup["cv11"].expected),
                  probes={}, replay="not requested")
    return output, lookup, sources


def run_batch(task, files, failure, names, runner, evaluate):
    grade = evaluate.batch(task, files, runner, "hidden", failure)
    return dict(status=grade["status"], passed=len(names) - len(grade["failed"]),
                failed=[names[i] for i in grade["failed"]],
                builds={m: dict(status=g["status"], failed=[names[i] for i in g["failed"]])
                        for m, g in grade["builds"].items()})


def audit(folder, root, replay, mod):
    data, evaluate, _, _, fingerprint = mod
    output, lookup, sources = check_run(root, folder, mod)
    probes = fixtures()
    output["probe_digest"] = fingerprint(probes)
    output["script_sha256"] = hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
    jobs = {}
    for key in KEYS:
        test = cases_for(lookup[key], probes[key], data)
        names = [name for name, _, _ in probes[key]]
        output["probes"][key] = dict(names=names, targets_verified=len(names))
        jobs[key] = test, names
    if not replay:
        return output
    image = evaluate.image_id()
    require(image == output["image"], "The installed worker differs from the original run")

    def docker(packet):
        return evaluate.docker(packet, image)

    # Check all reference implementations before sending any candidate.
    for key, (test, names) in jobs.items():
        ref = run_batch(test, test.correct, None, names, docker, evaluate)
        require(ref["status"] == "pass", f"{key} reference failed. Discard this replay. {ref}")
        output["probes"][key]["reference"] = ref
    for key, (test, names) in jobs.items():
        files, failure = sources[key]
        output["probes"][key]["selected"] = run_batch(test, files, failure, names, docker, evaluate)
    output["replay"] = "finished"
    return output


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run", type=Path, help="completed run directory, not the ZIP")
    parser.add_argument("--replay", action="store_true", help="use the original Docker worker")
    args = parser.parse_args()
    root = Path.cwd()
    require((root / "lab.py").is_file() and (root / "engineering/evaluate.py").is_file(),
            "Run from the verified LEB 2.0 release directory")
    sys.path.insert(0, str(root))
    from engineering import data, evaluate, reporting, tasks
    from bench.tasks import fingerprint
    result = audit(args.run, root, args.replay, (data, evaluate, reporting, tasks, fingerprint))
    print(json.dumps(result, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
