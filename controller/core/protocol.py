"""Versioned project identity, trusted validation and planning. Never use native candidate runs."""

import hashlib
import json
import re
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

from bench.tasks import fingerprint
from engineering import evaluate, run
from labworker import launch
from tools import operations as ops
from tools.operations import need
from tools.releases import evaluator_id

from .catalog import CORE, DEV, ROOT, TOTAL, suite

VERSION = "3.0.0"
SEED = 20261223
TRIALS = 3
TEMP = 0.2
RECEIPTS = ROOT / "checks" / "v3"
RUNS = ROOT / "runs" / "v3"


def source_id():
    """Exact source fingerprint, including the launcher and command parser."""
    paths = [ROOT / "codingtrials.py", ROOT / "codingtrials.cmd", ROOT / "tools/operations.py"]
    paths += sorted((ROOT / "controller" / "core").rglob("*.py"))
    paths += sorted((ROOT / "domains").rglob("boundaries.py"))
    paths += sorted((ROOT / "domains").rglob("core.py"))
    paths += sorted((ROOT / "domains").rglob("__init__.py"))
    return fingerprint([evaluate.code_id(), {
        str(p.relative_to(ROOT)): hashlib.sha256(p.read_bytes()).hexdigest() for p in paths
    }])


def code_id():
    """Evaluation release used for control receipts, comparisons and resuming."""
    return evaluator_id(source_id())


def descriptor(t):
    return dict(evaluate.task_info(t), difficulty=t.difficulty, core=CORE, real=t.floating,
                reference=fingerprint(t.correct))


def check_failures(failed):
    need(type(failed) is list and all(type(i) is int and 0 <= i < TOTAL for i in failed)
         and failed == sorted(set(failed)), "Invalid baseline indices")
    need(not {0, CORE-2, CORE-1}.intersection(failed)
         and any(i < DEV for i in failed)
         and any(DEV <= i < CORE for i in failed)
         and any(i >= CORE for i in failed), "Insufficient control coverage")


def control(t, image):
    # This private preflight function only receives bundled projects, never saved answers.
    runner = launch.run if image == evaluate.NATIVE else lambda job: evaluate.docker(job, image)
    evidence = {}
    for kind, sources in (("reference", t.correct), ("baseline", {p:t.base[p] for p in t.editable})):
        results = {}
        for partition in ("development", "hidden"):
            checked = evaluate.batch(t, sources, runner, partition)
            for mode in t.modes:
                result = checked["builds"][mode]
                need(result["status"] in ("pass", "wrong_answer") and
                     result["failed"] == checked["failed"],
                     f"{t.id} {kind} disagrees or failed in {mode}: {result}")
                results.setdefault(mode, []).extend(result["failed"])
        evidence[kind] = results
    validate(t, evidence)
    return evidence


def validate(t, record):
    failed = record["baseline"]["release"]
    check_failures(failed)
    need(record == {"reference": {m: [] for m in t.modes},
                    "baseline": {m: failed for m in t.modes}}, "Invalid controls for " + t.id)
    return dict(descriptor(t), baseline_failed=failed)


def receipt_path(code, image):
    need(bool(re.fullmatch(r"sha256:[a-f0-9]{64}", image)), "A Docker image ID is required")
    return RECEIPTS / (fingerprint([VERSION, code, image]) + ".json")


def verify(image):
    code = code_id()
    path = receipt_path(code, image)
    need(path.is_file(), "Missing matching v3 receipt. Run v3 setup.")
    raw = json.loads(path.read_text())
    digest = raw.pop("digest")
    projects = suite()
    need(digest == fingerprint(raw) and raw["version"] == VERSION and raw["code"] == code
         and raw["image"] == image and raw["tasks"] == [descriptor(t) for t in projects]
         and set(raw["controls"]) == {t.id for t in projects}, "Mismatched v3 controls")
    return [validate(t, raw["controls"][t.id]) for t in projects]


def setup(native=False, jobs=1):
    need(1 <= jobs <= 8, "Choose 1 to 8 workers.")
    code = code_id()
    if native:
        image = evaluate.NATIVE
    else:
        ops.linux_engine()
        image = evaluate.image_id()
        actual = ops.docker_output("run", "--rm", "--pull=never", "--network=none",
                                   "--read-only", "--cap-drop=ALL", "--user", "65534:65534",
                                   "--entrypoint", "/usr/bin/sha256sum", image, "/opt/launch.py")
        need(actual.split()[:1] == [hashlib.sha256((ROOT/"labworker/launch.py").read_bytes()).hexdigest()],
             "Installed worker differs from the frozen launcher.")
        path = receipt_path(code, image)
        if path.exists():
            verify(image)
            print("Reused 64 verified v3 control pairs. No inference.")
            return
    projects = suite()
    records = {}
    with ProcessPoolExecutor(jobs) as pool:
        for i, (t, record) in enumerate(zip(projects, pool.map(control, projects, [image]*len(projects))), 1):
            records[t.id] = record
            failed = record["baseline"]["release"]
            print(f"[{i:02}/64] {t.id} reference {TOTAL}/{TOTAL}, starter fails {len(failed)}", flush=True)
    need(code == code_id(), "Sources changed during preflight.")
    if not native:
        bundle = dict(version=VERSION, code=code, image=image,
                      tasks=[descriptor(t) for t in projects], controls=records)
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("x") as f:
            json.dump(dict(bundle, digest=fingerprint(bundle)), f, indent=2, allow_nan=False)
        verify(image)
    print(f"64/64 v3 control pairs passed on {image}. No inference.")


def manifest(args, projects, info, image):
    args.seed, args.track, args.direct_only = SEED, "projects", False
    args.repeats = 1 if args.smoke else TRIALS
    args.temperature, args.max_tokens, args.timeout = TEMP, 8192, 300
    by_id = {d["id"]: d for d in info}
    m = run.manifest_for(args, [by_id[t.id] for t in projects], image)
    p = m["protocol"]
    p.update(version=VERSION, code=code_id(), worker_code=ops.WORKER_RELEASE,
             grading="all-cases-all-builds", gpu_sampling=args.gpu)
    m["protocol_id"] = fingerprint(p)
    return m


def validate_manifest(m):
    p = m["protocol"]
    need(m["protocol_id"] == fingerprint(p) and p["version"] == VERSION
         and p["track"] == "projects" and p["code"] == code_id()
         and p["worker_code"] == ops.WORKER_RELEASE and p["case_seed"] == SEED
         and p["repeats"] == (1 if p["smoke"] else TRIALS)
         and p["temperature"] == TEMP and p["max_tokens"] == 8192 and p["timeout_s"] == 300
         and p["stages"] == ["direct","assisted"] and p["repair"] == "on_development_failure"
         and p["grading"] == "all-cases-all-builds", "Wrong suite or v3 source revision")
    projects = suite(p["smoke"])
    need(len(projects) == len(p["tasks"]), "Invalid task count")
    for t, d in zip(projects, p["tasks"]):
        check_failures(d["baseline_failed"])
        need(dict(descriptor(t), baseline_failed=d["baseline_failed"]) == d,
             "Unexpected task metadata for " + t.id)
    return projects


def plan(args):
    from . import results
    ops.local_endpoint(args)
    need(args.model and args.model.strip(), "Specify the exact served --model.")
    need(args.context > 0, "Record the actual positive --context.")
    need(re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_.-]*", args.label), "Use a simple label.")
    need(not (args.match and args.smoke), "Smoke runs are unranked.")
    ops.linux_engine()
    image = evaluate.image_id()
    info = verify(image)
    projects = suite(args.smoke)
    m = manifest(args, projects, info, image)
    if args.match:
        baseline, _, _ = results.load(args.match)
        diff = [k for k in sorted(set(m["protocol"]) | set(baseline["protocol"]))
                if m["protocol"].get(k) != baseline["protocol"].get(k)]
        need(not diff and m["protocol_id"] == baseline["protocol_id"],
             "Incompatible baseline. Check " + ", ".join(diff))
    folder = RUNS / (args.label + ("-smoke" if args.smoke else "-projects"))
    archive = Path(str(folder) + ".zip")
    need(not archive.exists() and not folder.is_symlink(), "Run output is already in use.")
    if args.resume:
        need(folder.is_dir() and not (folder/"complete.json").exists(), "Resume only an incomplete run.")
        need(json.loads((folder/"manifest.json").read_text()) == m, "Resume configuration differs.")
    else:
        need(not folder.exists(), "Use a fresh label or --resume.")
    return m, projects, folder, archive
