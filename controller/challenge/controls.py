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
from tools.releases import evaluator_id

from ..core import protocol as pack
from ..core.catalog import CORE, DEV, ROOT, TOTAL
from ..scope import CHALLENGES
from ..catalog import COLLECTION, REVISIONS
from ..collection_tasks import IDS as COLLECTION_IDS
from .. import composition, interactions, pipelines, revision, stress, systems

RECEIPTS = ROOT / "checks" / "challenge"


def source_id(profile):
    # Include the shared builders and relocated domain implementations.
    paths = [*sorted((ROOT / "domains").rglob("*.py")),
             *sorted((ROOT / "controller" / "challenge").glob("*.py")),
             ROOT / "controller" / "expanded.py", ROOT / "controller" / "advanced.py"]
    if profile == "challenge-4":
        paths.append(ROOT / "controller" / "frontier.py")
    if profile in COLLECTION:
        builder = "pipelines.py" if profile in (pipelines.PACK, pipelines.Revised.PACK) else "collection_tasks.py"
        if profile == interactions.PACK:
            paths.append(ROOT / "controller" / "interactions.py")
        if profile in (composition.PACK, composition.Revised.PACK):
            paths.append(ROOT / "controller" / "composition.py")
        if profile in REVISIONS:
            paths.append(ROOT / "controller" / "revision.py")
        if profile == stress.PACK:
            paths.append(ROOT / "controller" / "stress.py")
        if profile in (systems.PACK, interactions.PACK, composition.PACK, composition.Revised.PACK, stress.PACK, *REVISIONS):
            builder = "systems.py"
        paths.append(ROOT / "controller" / builder)
    if profile == "challenge-5-pilot" or profile in COLLECTION:
        paths.append(ROOT / "controller" / "pilot.py")
    return fingerprint([CHALLENGES[profile].PACK, pack.code_id(), {
        f.relative_to(ROOT).as_posix(): hashlib.sha256(f.read_bytes()).hexdigest() for f in paths
    }])


def code_id(profile="challenge"):
    return evaluator_id(source_id(profile))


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
    strict = any(t.id in ids for ids in (COLLECTION_IDS, pipelines.IDS, systems.IDS,
                                         interactions.IDS, composition.IDS, stress.IDS, revision.IDS))
    if strict:
        need(len(t.controls) == 4 and "alternate" in t.controls, "Expected two solutions and three faults")
    for name, builds in record.items():
        bad = builds["release"]
        failures(bad)
        need(builds == {mode: bad for mode in t.modes}, "Builds disagree for " + name)
        if name in ("reference", "alternate"):
            need(not bad, f"{t.id} {name} failed {bad}")
        elif name == "starter":
            baseline(bad)
        else:
            if strict:
                need(all(i >= DEV for i in bad), f"{t.id} {name} must pass development")
            need(any(i >= DEV for i in bad), f"{t.id} withheld cases missed {name}")
    if strict:
        signatures = {tuple(record[k]["release"]) for k in t.controls if k != "alternate"}
        need(len(signatures) == 3, f"{t.id} faults must fail distinct sets of withheld cases")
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


def path_for(code, image, profile="challenge"):
    need(re.fullmatch(r"sha256:[a-f0-9]{64}", image), "A Docker image ID is required")
    root = RECEIPTS if profile == "challenge" else RECEIPTS / profile
    return root / (fingerprint([CHALLENGES[profile].PACK, code, image]) + ".json")


def verify(image, profile="challenge"):
    code = code_id(profile)
    path = path_for(code, image, profile)
    need(path.is_file(), f"Missing matching controls. Run the controller with setup --profile {profile}.")
    data = json.loads(path.read_text())
    digest = data.pop("digest")
    projects = CHALLENGES[profile].suite()
    need(digest == fingerprint(data) and data["pack"] == CHALLENGES[profile].PACK and data["code"] == code
         and data["image"] == image and data["tasks"] == [pack.descriptor(t) for t in projects]
         and set(data["controls"]) == {t.id for t in projects}, "Mismatched Challenge controls")
    return [validate(t, data["controls"][t.id]) for t in projects]


def setup(jobs, profile="challenge"):
    need(1 <= jobs <= 8, "Choose 1 to 8 workers.")
    ops.linux_engine()
    image = evaluate.image_id()
    code = code_id(profile)
    path = path_for(code, image, profile)
    if path.exists():
        print(f"Reused {len(verify(image, profile))} verified Challenge projects. No inference.")
        return
    actual = ops.docker_output("run", "--rm", "--pull=never", "--network=none",
                               "--read-only", "--cap-drop=ALL", "--user", "65534:65534",
                               "--entrypoint", "/usr/bin/sha256sum", image, "/opt/launch.py")
    need(actual.split()[:1] == [hashlib.sha256((ROOT/"labworker/launch.py").read_bytes()).hexdigest()],
         "Worker launcher differs from this release.")
    projects = CHALLENGES[profile].suite()
    records = {}
    with ProcessPoolExecutor(jobs) as pool:
        results = pool.map(control, projects, [image]*len(projects))
        for t, result in zip(projects, results):
            records[t.id] = result
            print(f"[{len(records)}/{len(projects)}] {t.id} both solutions passed, "
                  "starter and three faults detected", flush=True)
    need(code == code_id(profile), "Challenge sources changed during setup")
    data = dict(pack=CHALLENGES[profile].PACK, code=code, image=image, tasks=[pack.descriptor(t) for t in projects],
                controls=records)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("x") as f:
        json.dump(dict(data, digest=fingerprint(data)), f, indent=2, allow_nan=False)
    print(f"{len(verify(image, profile))} Challenge projects verified. No inference.")


def doctor(strict, profile="challenge"):
    state = dict(pack=CHALLENGES[profile].PACK, worker=evaluate.IMAGE, verified_controls=0, issues=[])
    try:
        ops.linux_engine()
        state["image"] = evaluate.image_id()
        state["verified_controls"] = len(verify(state["image"], profile))
        state["transport"] = ops.route(os.getenv("LEB_TRANSPORT") or "auto")
        ops.ready_transport(SimpleNamespace(windows=state["transport"] == "windows"))
    except (OSError, ValueError, TypeError, KeyError, InfrastructureError, subprocess.SubprocessError) as e:
        state["issues"].append(str(e))
    state["ready"] = not state["issues"] and state["verified_controls"] == len(CHALLENGES[profile].suite())
    ops.emit(state)
    return int(strict and not state["ready"])
