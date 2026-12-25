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
from v3.catalog import ROOT

from . import challenge, scope
from .challenge import controls

VERSION = "4.0.0-preview.4"
PRIOR_CHALLENGE = "4.0.0-preview.3"
CHALLENGE_CODE = "d228571682dec000fdf893be039b7dad537dd03dfcbe5c79d69518677077e064"
CHALLENGE_PACK_CODE = "88e1800154d941cd99ab084fee9968c42f3f617dd41a4975b7e261811457facf"
# The first preview shipped a static table. Accept it only for reading sealed evidence.
PREVIOUS = "4.0.0-preview.1"
PREVIOUS_CODE = "8956e310197d559b1ff8996875bad5da2af3d21eb1d5888645855650e549396f"
PRIOR_DASHBOARD = "4.0.0-preview.2"
PRIOR_CODE = "892efe2cb1d274707b646cde8485540a18307f131e86a94b4bb8b7706690b296"
RUNS = ROOT / "runs" / "v4"


def code_id():
    paths = [ROOT / "ct4.cmd", *sorted((ROOT / "ct4").rglob("*.py"))]
    return fingerprint({str(f.relative_to(ROOT)): hashlib.sha256(f.read_bytes()).hexdigest()
                        for f in paths})


def schedule(items, smoke, profile="preview", repeats=None):
    # Filter a stable permutation so a single domain keeps its original relative order.
    ids = {t.id for t in items}
    full = dict(tasks=[dict(id=t.id) for t in scope.projects("all", smoke, profile)],
                case_seed=pack.SEED, repeats=repeats or (1 if smoke else pack.TRIALS))
    return [[key, trial] for key, trial in run.schedule({"protocol": full}) if key in ids]


def settings(items, domain, smoke, profile="preview", confirmation=False):
    hard = profile in scope.CHALLENGES
    need(not confirmation or (hard and not smoke), "Invalid confirmation mode")
    repeats = 1 if smoke else 5 if confirmation else pack.TRIALS
    return dict(version=VERSION, domain=domain, pack=scope.CHALLENGES[profile].PACK if hard else "v3-projects",
                pack_code=controls.code_id(profile) if hard else pack.code_id(),
                code=code_id(), worker_code=ops.RELEASE, track="challenge" if hard else "projects",
                case_seed=pack.SEED, smoke=smoke, repeats=repeats,
                temperature=pack.TEMP, max_tokens=8192, timeout_s=300,
                stages=["direct", "assisted"], repair="on_development_failure",
                grading="all-cases-all-builds", schedule=schedule(items, smoke, profile, repeats))


def validate(manifest, *, reading=False):
    p = manifest["protocol"]
    need(manifest["protocol_id"] == fingerprint(p), "Changed protocol")
    legacy = {PREVIOUS: PREVIOUS_CODE, PRIOR_DASHBOARD: PRIOR_CODE, PRIOR_CHALLENGE: CHALLENGE_CODE}
    previous = reading and p.get("version") in legacy
    need(p.get("version") == VERSION or previous, "Expected a v4 preview run")
    need(type(p["smoke"]) is bool and type(p["windows"]) is bool
         and type(p["context"]) is int and p["context"] > 0
         and re.fullmatch(r"sha256:[a-f0-9]{64}", p["image"])
         and re.fullmatch(r"auto|off|[0-9]+", p["gpu_sampling"]), "Invalid run settings")
    profiles = {module.PACK: name for name, module in scope.CHALLENGES.items()}
    profile = profiles.get(p["pack"], "preview")
    hard = profile != "preview"
    if previous and hard:
        need(p["version"] == PRIOR_CHALLENGE and p["pack"] == challenge.PACK, "Unknown historical pack")
    items = scope.projects(p["domain"], p["smoke"], profile)
    expected = settings(items, p["domain"], p["smoke"], profile, p["repeats"] == 5)
    if previous:
        expected.update(version=p["version"], code=legacy[p["version"]])
        if hard:
            expected["pack_code"] = CHALLENGE_PACK_CODE
    need(all(p[key] == v for key, v in expected.items()), "Wrong protocol, schedule or source")
    need(len(p["tasks"]) == len(items), "Wrong project count for domain")
    for project, saved in zip(items, p["tasks"]):
        check = controls.baseline if hard else pack.check_failures
        check(saved["baseline_failed"])
        need(dict(pack.descriptor(project), baseline_failed=saved["baseline_failed"]) == saved,
             "Unexpected project for domain " + p["domain"])
    return items


def compatible(a, b):
    left, right = a["protocol"], b["protocol"]
    need(not left["smoke"] and not right["smoke"], "Smoke runs are unranked")
    need(left["pack"] == right["pack"], "Different project packs")
    need(left["domain"] == right["domain"], "Different domains. Match the same scope.")
    need(a["protocol_id"] == b["protocol_id"], "Different protocols. Check the plan settings.")


def comparison_path(folder):
    return folder.with_name(folder.name + "-comparison.html")


def plan(args):
    from . import report
    items = scope.projects(args.domain, args.smoke, args.profile)
    hard = args.profile in scope.CHALLENGES
    need(re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_.-]*", args.label), "Use a simple run label")
    need(args.model and args.model.strip(), "Specify --model with the exact served ID")
    need(args.context > 0, "Record the actual positive --context")
    need(re.fullmatch("auto|off|[0-9]+", args.gpu), "Use --gpu auto, off or a device index")
    need(not (args.match and args.smoke), "Smoke runs are unranked")
    ops.local_endpoint(args)
    ops.linux_engine()
    image = evaluate.image_id()
    # Receive the existing complete worker receipt. Filtering never runs unselected jobs.
    info = controls.verify(image, args.profile) if hard else pack.verify(image)
    manifest = pack.manifest(args, items, info, image)
    p = manifest["protocol"]
    p.update(settings(items, args.domain, args.smoke, args.profile, args.confirmation))
    manifest["protocol_id"] = fingerprint(p)
    validate(manifest)
    if args.match:
        compatible(report.load(args.match)[0], manifest)
    kind = "smoke" if args.smoke else "projects"
    if args.confirmation:
        kind = "confirmation"
    folder = (RUNS / args.profile if hard else RUNS) / f"{args.label}-{args.domain}-{kind}"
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
