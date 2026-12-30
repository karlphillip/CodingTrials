"""Plan only the selected projects, with a scope-bound protocol and output path."""

import hashlib
import re
from pathlib import Path

from bench.tasks import fingerprint
from engineering import evaluate, run
from tools import operations as ops
from tools.operations import need
from tools.releases import evaluator_id

from .core import protocol as pack
from .core import results as evidence
from .core.catalog import ROOT
from . import challenge, collection, scope, seeds
from .challenge import controls

PREVIEW5 = "4.0.0-preview.5"
PREVIEW6 = "4.0.0-preview.6"
PREVIEW6_CODE = "108fd0b7469fb85c3d65b37303cfa5c9bcc923d81f907631493bb2f58716898d"
SEEDED = "4.0.0-preview.7"
VERSION = SEEDED
PREVIEW5_CODE = "7e3436c6ea31e5c37cdc1e060285fa11b160f3c9b10466ac4c900b4500dedb60"
PREVIEW5_PACKS = {
    "challenge": "3e0fa5e6f4dd37abdd931a77a36c577d4ced15ad0ee7a9a3e6d4034fa950e4ec",
    "challenge-2": "28b3e5e38cb503f08f5858e89e22a9838814bb1fb0b878e5ff97e112ffeb465b",
    "challenge-3": "4d9abcfc633e44ae5b3b589044b15a839dc1742af0013b1554bfd8f6900395d2",
}
PREVIEW4 = "4.0.0-preview.4"
PREVIEW4_CODE = "c001457a000ce0a59b3f8a88bddd9b457651dde2b6ae45e228d4a1a24febf559"
PREVIEW4_PACKS = {
    "challenge": "179de03bd90ea4652a23737ab131f857ea9820d36a89ba257bdc8d082a588417",
    "challenge-2": "1bd21a15f4af6634fb4ed2d5961c52e5d61d40a425c3257c4ca53024a5bf7998",
}
BUDGETS = (8192, 16384, 32768)
STUDY_TIMEOUT = 900
PRIOR_CHALLENGE = "4.0.0-preview.3"
CHALLENGE_CODE = "d228571682dec000fdf893be039b7dad537dd03dfcbe5c79d69518677077e064"
CHALLENGE_PACK_CODE = "88e1800154d941cd99ab084fee9968c42f3f617dd41a4975b7e261811457facf"
# The first preview shipped a static table. Accept it only for reading sealed evidence.
PREVIOUS = "4.0.0-preview.1"
PREVIOUS_CODE = "8956e310197d559b1ff8996875bad5da2af3d21eb1d5888645855650e549396f"
PRIOR_DASHBOARD = "4.0.0-preview.2"
PRIOR_CODE = "892efe2cb1d274707b646cde8485540a18307f131e86a94b4bb8b7706690b296"
RUNS = ROOT / "runs" / "v4"


def source_id():
    # The release manifest covers the regression suite. Editing a test alone
    # must not invalidate control receipts, comparisons or an interrupted run.
    package = ROOT / "controller"
    paths = [ROOT / "controller.cmd", ROOT / "controller.sh"]
    paths += sorted(p for p in package.rglob("*.py") if not p.is_relative_to(package / "tests"))
    paths += sorted((ROOT / "domains").rglob("*.py"))
    paths += sorted((ROOT / "domains").glob("*/catalog.json"))
    return fingerprint({str(f.relative_to(ROOT)): hashlib.sha256(f.read_bytes()).hexdigest()
                        for f in paths})


def code_id():
    return evaluator_id(source_id())


def schedule(items, smoke, profile="preview", repeats=None, difficulty=None):
    # Filter a stable permutation so a single domain keeps its original relative order.
    ids = {t.id for t in items}
    full = dict(tasks=[dict(id=t.id) for t in scope.projects("all", smoke, profile, difficulty if smoke else None)],
                case_seed=pack.SEED, repeats=repeats or (1 if smoke else pack.TRIALS))
    return [[key, trial] for key, trial in run.schedule({"protocol": full}) if key in ids]


def selection(domain, smoke, profile, project, difficulty=None):
    need(profile in scope.RUNNABLE, "Use benchmark for Challenge 4")
    items = scope.projects(domain, smoke, profile, difficulty)
    if project is None:
        return items
    subset = [t for t in items if t.id == project]
    need(len(subset) == 1 and domain != "all", "Select one project within its --domain")
    return subset


def settings(items, domain, smoke, profile="preview", confirmation=False, *,
             budget=None, project=None, telemetry=False, difficulty=None, seed_policy="distinct"):
    need(type(telemetry) is bool, "Invalid telemetry mode")
    extra = {}
    if difficulty:
        extra["difficulty"] = difficulty
    if telemetry:
        extra["telemetry"] = "device-v1"
    if budget is not None:
        need(profile in scope.CHALLENGES and not (smoke or confirmation)
             and type(budget) is int and budget in BUDGETS, "Invalid token budget study")
        extra["study"] = "token-budget"
        if project is not None:
            extra["project"] = project
    else:
        need(project is None, "--project requires --budget")
    hard = profile in scope.CHALLENGES
    need(not confirmation or (hard and not smoke), "Invalid confirmation mode")
    repeats = 1 if smoke else 5 if confirmation else pack.TRIALS
    name = scope.CHALLENGES[profile].PACK if hard else "complete" if profile == "complete" else "v3-projects"
    order = schedule(items, smoke, profile, repeats, difficulty)
    if VERSION == SEEDED:
        extra["generation_seeds"] = seeds.policy(order, seed_policy)
    return dict(version=VERSION, domain=domain, pack=name, pack_code=collection.code_id(profile),
                code=code_id(), worker_code=ops.RELEASE, track="challenge" if hard else "projects",
                case_seed=pack.SEED, smoke=smoke, repeats=repeats,
                temperature=pack.TEMP, max_tokens=budget or 8192, timeout_s=STUDY_TIMEOUT if budget else 300,
                stages=["direct", "assisted"], repair="on_development_failure",
                grading="all-cases-all-builds", schedule=order, **extra)


def validate(manifest, *, reading=False):
    p = manifest["protocol"]
    need(manifest["protocol_id"] == fingerprint(p), "Changed protocol")
    legacy = {PREVIOUS: PREVIOUS_CODE, PRIOR_DASHBOARD: PRIOR_CODE, PRIOR_CHALLENGE: CHALLENGE_CODE,
              PREVIEW4: PREVIEW4_CODE, PREVIEW5: PREVIEW5_CODE, PREVIEW6: PREVIEW6_CODE}
    previous = reading and p.get("version") in legacy
    need(p.get("version") == VERSION or previous, "Expected a v4 preview run")
    need(type(p["smoke"]) is bool and type(p["windows"]) is bool
         and type(p["context"]) is int and p["context"] > 0
         and type(p["max_tokens"]) is int
         and re.fullmatch(r"sha256:[a-f0-9]{64}", p["image"])
         and re.fullmatch(r"auto|off|[0-9]+", p["gpu_sampling"]), "Invalid run settings")
    profiles = {module.PACK: name for name, module in scope.CHALLENGES.items()}
    profiles.update({"complete": "complete", "v3-projects": "preview"})
    need(p["pack"] in profiles, "Unknown project pack")
    profile = profiles[p["pack"]]
    hard = profile in scope.CHALLENGES
    need(not previous or p["version"] == PREVIEW6 or (profile != "complete" and "difficulty" not in p), "Invalid historical selection")
    need("difficulty" not in p or isinstance(p["difficulty"], str), "Invalid difficulty")
    modern = not previous or p["version"] in (PREVIEW5, PREVIEW6)
    study = "study" in p
    need(not study or (modern and p["study"] == "token-budget" and p["max_tokens"] in BUDGETS),
         "Unknown budget study")
    need("project" not in p or (study and isinstance(p["project"], str)), "Invalid project scope")
    need("telemetry" not in p or (modern and p["telemetry"] == "device-v1"
                                   and p["gpu_sampling"] != "off"), "Invalid telemetry")
    if previous and hard and p["version"] not in (PREVIEW4, PREVIEW5, PREVIEW6):
        need(p["version"] == PRIOR_CHALLENGE and p["pack"] == challenge.PACK, "Unknown historical pack")
    items = selection(p["domain"], p["smoke"], profile, p.get("project"), p.get("difficulty"))
    policy = p.get("generation_seeds", {})
    need(isinstance(policy, dict), "Invalid generation seed settings")
    if p["version"] == SEEDED:
        need("mode" in policy, "Missing generation seed policy")
    else:
        need("generation_seeds" not in p, "Unexpected historical generation seeds")
    expected = settings(items, p["domain"], p["smoke"], profile, p["repeats"] == 5,
                        budget=p["max_tokens"] if study else None, project=p.get("project"),
                        telemetry="telemetry" in p, difficulty=p.get("difficulty"),
                        seed_policy=policy.get("mode", "distinct"))
    if study:
        need(p["context"] > p["max_tokens"], "Token budget leaves no prompt space")
    if previous:
        expected.pop("generation_seeds", None)
        expected.update(version=p["version"], code=legacy[p["version"]])
        if hard and p["version"] == PREVIEW5:
            expected["pack_code"] = PREVIEW5_PACKS[profile]
        if hard and p["version"] == PREVIEW4:
            need(profile in PREVIEW4_PACKS, "Unknown Preview 4 collection")
            expected["pack_code"] = PREVIEW4_PACKS[profile]
        if hard and p["version"] == PRIOR_CHALLENGE:
            expected["pack_code"] = CHALLENGE_PACK_CODE
    need(all(p[key] == v for key, v in expected.items()), "Wrong protocol, schedule or source")
    need(len(p["tasks"]) == len(items), "Wrong project count for domain")
    for project, saved in zip(items, p["tasks"]):
        check = controls.baseline if isinstance(project, challenge.Challenge) else pack.check_failures
        check(saved["baseline_failed"])
        need(dict(pack.descriptor(project), baseline_failed=saved["baseline_failed"]) == saved,
             "Unexpected project for domain " + p["domain"])
    return items


def compatible(a, b):
    left, right = a["protocol"], b["protocol"]
    need(not left["smoke"] and not right["smoke"], "Smoke runs are unranked")
    need("study" not in left and "study" not in right, "Unranked studies use budget-report")
    need(left["pack"] == right["pack"], "Different project packs")
    need(left["domain"] == right["domain"], "Different domains. Match the same scope.")
    need(left.get("difficulty") == right.get("difficulty"), "Different difficulties")
    need(a["protocol_id"] == b["protocol_id"], "Different protocols. Check the plan settings.")


def comparison_path(folder):
    return folder.with_name(folder.name + "-comparison.html")


def plan(args):
    from . import report
    items = selection(args.domain, args.smoke, args.profile, args.project, args.difficulty)
    if args.budget:
        need(not args.match and args.context > args.budget, "Studies require prompt space and no --match")
    need(re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_.-]*", args.label), "Use a simple run label")
    need(args.model and args.model.strip(), "Specify --model with the exact served ID")
    need(args.context > 0, "Record the actual positive --context")
    need(re.fullmatch("auto|off|[0-9]+", args.gpu), "Use --gpu auto, off or a device index")
    need(not (args.match and args.smoke), "Smoke runs are unranked")
    ops.local_endpoint(args)
    ops.linux_engine()
    image = evaluate.image_id()
    # Receive the existing complete worker receipt. Filtering never runs unselected jobs.
    info = collection.verify(image, args.profile)
    manifest = pack.manifest(args, items, info, image)
    p = manifest["protocol"]
    p.update(settings(items, args.domain, args.smoke, args.profile, args.confirmation,
                      budget=args.budget, project=args.project, telemetry=args.telemetry, difficulty=args.difficulty,
                      seed_policy=args.seed_policy))
    manifest["protocol_id"] = fingerprint(p)
    validate(manifest)
    if args.match:
        compatible(report.load(args.match)[0], manifest)
    kind = "smoke" if args.smoke else "projects"
    if args.confirmation:
        kind = "confirmation"
    root = RUNS if args.profile == "preview" else RUNS / args.profile
    level = "-" + args.difficulty if args.difficulty else ""
    folder = root / f"{args.label}-{args.domain}{level}-{kind}"
    if args.budget:
        target = args.project or args.domain
        folder = RUNS / "studies" / args.profile / f"{args.label}-{target}{level}-{args.budget}"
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
