"""Independent receipts for the Challenge pack, bound to the immutable worker image."""

from concurrent.futures import ProcessPoolExecutor
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
from types import SimpleNamespace

from bench.tasks import fingerprint
from bench.grader import InfrastructureError
from engineering import evaluate
from labworker import launch
from tools import operations as ops
from tools.operations import need
from v3 import protocol as pack
from v3.catalog import CORE, DEV, ROOT, TOTAL

from . import PACK, suite

RECEIPTS = ROOT / "checks" / "challenge"


def code_id():
    return fingerprint([pack.code_id(), {
        f.name: hashlib.sha256(f.read_bytes()).hexdigest()
        for f in Path(__file__).parent.glob("*.py")
    }])


def failures(indices):
    need(type(indices) is list and all(type(i) is int and 0 <= i < TOTAL for i in indices)
         and indices == sorted(set(indices)), "Invalid challenge failure indices")


def baseline(indices):
    failures(indices)
    need(any(i < DEV for i in indices) and any(DEV <= i < CORE for i in indices)
         and any(i >= CORE for i in indices) and any(i not in indices for i in range(DEV, TOTAL)),
         "Starter must pass a withheld regression and fail in all three partitions")


def validate(t, record):
    need(set(record) == {"reference", "starter", *t.controls}, "Missing controls for " + t.id)
    for name, builds in record.items():
        bad = builds["release"]
        failures(bad)
        need(builds == {mode: bad for mode in t.modes}, "Builds disagree for " + name)
        if name in ("reference", "alternate"):
            need(not bad, f"{t.id} {name} failed {bad}")
        elif name == "starter":
            baseline(bad)
        else:
            need(any(i >= DEV for i in bad), f"{t.id} withheld cases missed {name}")
    return dict(pack.descriptor(t), baseline_failed=record["starter"]["release"])


def control(t, image):
    # Only the bundled sources from suite() enter this preflight. There is no
    # native execution path for a user submission or an archived response.
    runner = launch.run if image == evaluate.NATIVE else lambda job: evaluate.docker(job, image)
    record = {}
    for name, files in {"reference": t.correct, "starter": {p: t.base[p] for p in t.editable},
                        **t.controls}.items():
        builds = record[name] = {m: [] for m in t.modes}
        for part in ("development", "hidden"):
            checked = evaluate.batch(t, files, runner, part)
            for mode, result in checked["builds"].items():
                need(result["status"] in ("pass", "wrong_answer"),
                     f"{t.id} {name} {part} {mode} did not run cleanly: {result}")
                builds[mode].extend(result["failed"])
    validate(t, record)
    return record


def path_for(code, image):
    need(re.fullmatch(r"sha256:[a-f0-9]{64}", image), "A Docker image ID is required")
    return RECEIPTS / (fingerprint([PACK, code, image]) + ".json")


def verify(image):
    code = code_id()
    path = path_for(code, image)
    need(path.is_file(), "Missing matching controls. Run ct4 setup --profile challenge.")
    data = json.loads(path.read_text())
    digest = data.pop("digest")
    projects = suite()
    need(digest == fingerprint(data) and data["pack"] == PACK and data["code"] == code
         and data["image"] == image and data["tasks"] == [pack.descriptor(t) for t in projects]
         and set(data["controls"]) == {t.id for t in projects}, "Mismatched Challenge controls")
    return [validate(t, data["controls"][t.id]) for t in projects]


def setup(jobs):
    need(1 <= jobs <= 8, "Choose 1 to 8 workers.")
    ops.linux_engine()
    image = evaluate.image_id()
    code = code_id()
    path = path_for(code, image)
    if path.exists():
        print(f"Reused {len(verify(image))} verified Challenge projects. No inference.")
        return
    actual = ops.docker_output("run", "--rm", "--pull=never", "--network=none",
                               "--read-only", "--cap-drop=ALL", "--user", "65534:65534",
                               "--entrypoint", "/usr/bin/sha256sum", image, "/opt/launch.py")
    need(actual.split()[:1] == [hashlib.sha256((ROOT/"labworker/launch.py").read_bytes()).hexdigest()],
         "Worker launcher differs from this release.")
    projects = suite()
    records = {}
    with ProcessPoolExecutor(jobs) as pool:
        results = pool.map(control, projects, [image]*len(projects))
        for t, result in zip(projects, results):
            records[t.id] = result
            print(f"[{len(records)}/{len(projects)}] {t.id} both solutions passed, "
                  "starter and three faults detected", flush=True)
    need(code == code_id(), "Challenge sources changed during setup")
    data = dict(pack=PACK, code=code, image=image, tasks=[pack.descriptor(t) for t in projects],
                controls=records)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("x") as f:
        json.dump(dict(data, digest=fingerprint(data)), f, indent=2, allow_nan=False)
    print(f"{len(verify(image))} Challenge projects verified. No inference.")


def doctor(strict):
    state = dict(pack=PACK, worker=evaluate.IMAGE, verified_controls=0, issues=[])
    try:
        ops.linux_engine()
        state["image"] = evaluate.image_id()
        state["verified_controls"] = len(verify(state["image"]))
        state["transport"] = ops.route(os.getenv("LEB_TRANSPORT") or "auto")
        ops.ready_transport(SimpleNamespace(windows=state["transport"] == "windows"))
    except (OSError, ValueError, TypeError, KeyError, InfrastructureError, subprocess.SubprocessError) as e:
        state["issues"].append(str(e))
    state["ready"] = not state["issues"] and state["verified_controls"] == 8
    ops.emit(state)
    return int(strict and not state["ready"])
