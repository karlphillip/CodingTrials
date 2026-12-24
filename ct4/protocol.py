"""Plan only the selected projects, with a scope-bound protocol and output path."""

import hashlib
import re
from pathlib import Path

from bench.tasks import fingerprint
from engineering import evaluate, run
from tools import operations as ops
from tools.operations import need
from v3 import protocol as pack
from v3 import results as evidence
from v3.catalog import ROOT, suite

from . import scope

VERSION = "4.0.0-preview.2"
# The first preview shipped a static table. Accept it only for reading sealed evidence.
PREVIOUS = "4.0.0-preview.1"
PREVIOUS_CODE = "8956e310197d559b1ff8996875bad5da2af3d21eb1d5888645855650e549396f"
RUNS = ROOT / "runs" / "v4"


def code_id():
    paths = [ROOT / "ct4.cmd", *sorted((ROOT / "ct4").rglob("*.py"))]
    return fingerprint({str(f.relative_to(ROOT)): hashlib.sha256(f.read_bytes()).hexdigest()
                        for f in paths})


def schedule(items, smoke):
    # Filter a stable permutation so a single domain keeps its original relative order.
    ids = {t.id for t in items}
    full = dict(tasks=[dict(id=t.id) for t in suite(smoke)], case_seed=pack.SEED,
                repeats=1 if smoke else pack.TRIALS)
    return [[key, trial] for key, trial in run.schedule({"protocol": full}) if key in ids]


def settings(items, domain, smoke):
    return dict(version=VERSION, domain=domain, pack="v3-projects", pack_code=pack.code_id(),
                code=code_id(), worker_code=ops.RELEASE, track="projects",
                case_seed=pack.SEED, smoke=smoke, repeats=1 if smoke else pack.TRIALS,
                temperature=pack.TEMP, max_tokens=8192, timeout_s=300,
                stages=["direct", "assisted"], repair="on_development_failure",
                grading="all-cases-all-builds", schedule=schedule(items, smoke))


def validate(manifest, *, reading=False):
    p = manifest["protocol"]
    need(manifest["protocol_id"] == fingerprint(p), "Changed protocol")
    previous = reading and p.get("version") == PREVIOUS
    need(p.get("version") == VERSION or previous, "Expected a v4 preview run")
    need(type(p["smoke"]) is bool and type(p["windows"]) is bool
         and type(p["context"]) is int and p["context"] > 0
         and re.fullmatch(r"sha256:[a-f0-9]{64}", p["image"])
         and re.fullmatch(r"auto|off|[0-9]+", p["gpu_sampling"]), "Invalid run settings")
    items = scope.projects(p["domain"], p["smoke"])
    expected = settings(items, p["domain"], p["smoke"])
    if previous:
        expected.update(version=PREVIOUS, code=PREVIOUS_CODE)
    need(all(p[key] == v for key, v in expected.items()), "Wrong protocol, schedule or source")
    need(len(p["tasks"]) == len(items), "Wrong project count for domain")
    for project, saved in zip(items, p["tasks"]):
        pack.check_failures(saved["baseline_failed"])
        need(dict(pack.descriptor(project), baseline_failed=saved["baseline_failed"]) == saved,
             "Unexpected project for domain " + p["domain"])
    return items


def compatible(a, b):
    left, right = a["protocol"], b["protocol"]
    need(not left["smoke"] and not right["smoke"], "Smoke runs are unranked")
    need(left["domain"] == right["domain"], "Different domains. Match the same scope.")
    need(a["protocol_id"] == b["protocol_id"], "Different protocols. Check the plan settings.")


def comparison_path(folder):
    return folder.with_name(folder.name + "-comparison.html")


def plan(args):
    from . import report
    items = scope.projects(args.domain, args.smoke)
    need(re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_.-]*", args.label), "Use a simple run label")
    need(args.model and args.model.strip(), "Specify --model with the exact served ID")
    need(args.context > 0, "Record the actual positive --context")
    need(re.fullmatch("auto|off|[0-9]+", args.gpu), "Use --gpu auto, off or a device index")
    need(not (args.match and args.smoke), "Smoke runs are unranked")
    ops.local_endpoint(args)
    ops.linux_engine()
    image = evaluate.image_id()
    # Receive the existing complete worker receipt. Filtering never runs unselected jobs.
    info = pack.verify(image)
    manifest = pack.manifest(args, items, info, image)
    p = manifest["protocol"]
    p.update(settings(items, args.domain, args.smoke))
    manifest["protocol_id"] = fingerprint(p)
    validate(manifest)
    if args.match:
        compatible(report.load(args.match)[0], manifest)
    kind = "smoke" if args.smoke else "projects"
    folder = RUNS / f"{args.label}-{args.domain}-{kind}"
    archive = Path(str(folder) + ".zip")
    need(not archive.exists() and not folder.is_symlink(), "Run output is already in use")
    if args.match:
        page = comparison_path(folder)
        need(all(not f.exists() and not f.is_symlink() for f in (page, page.with_suffix(".json"))),
             "Comparison output is already in use")
    if args.resume:
        need(folder.is_dir() and not (folder / "complete.json").exists(),
             "Resume only an incomplete run of the same domain")
        need(evidence.read(folder / "manifest.json") == manifest, "Resume configuration differs")
        report.checked_rows(folder, manifest, complete=False)
    else:
        need(not folder.exists(), "Use a new label or --resume")
    return manifest, folder, archive
