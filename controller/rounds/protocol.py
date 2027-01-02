"""Two-round packs. The model card identifies the contestant, never the task schedule."""
from datetime import date
import platform
import re
from pathlib import Path

from bench.tasks import fingerprint
from engineering import evaluate, run
from tools import operations as ops
from tools.operations import need
from tools.releases import two_round_id, pilot_id, scoring_id, pipeline_id, revised_pipeline_id, systems_id, interaction_id, composition_id, revised_composition_id, stress_id, revision_id

from . import config
from .. import catalog, collection, frontier, pilot, protocol as legacy, scope, seeds
from ..core import protocol as core
from ..core.results import read

VERSION = "5.0.0"
RUNS = core.ROOT / "runs" / "v5" / frontier.PACK
PILOT_RUNS = RUNS.parent / pilot.PACK
COLLECTION_RUNS = RUNS.parent
TOKENS = 16384
SECONDS = 360
CARD = ("model_name", "model_version", "effort", "context", "drafting", "loops",
        "pictures", "strata_version", "engine_version", "date")


def is_current(folder):
    path = folder / "manifest.json"
    return path.is_file() and read(path).get("protocol", {}).get("version") == VERSION


def arguments(commands, input_path):
    parser = commands.add_parser("benchmark", help="official two-round benchmark")
    parser.add_argument("label")
    parser.add_argument("--profile", choices=catalog.TWO_ROUND, default=frontier.PACK)
    parser.add_argument("--domain", default="all", type=scope.canonical)
    parser.add_argument("--smoke", action="store_true", help="opt in to an unranked check instead of scoring")
    parser.add_argument("--plan", action="store_true", help="stop after the automatic preflight, without inference")
    parser.add_argument("--resume", action="store_true")
    parser.add_argument("--match", type=input_path)
    parser.add_argument("--effort-only", action="store_true",
                        help="require --match with only the recorded effort and date differing")
    config.connection(parser, input_path)
    parser.add_argument("--model-name", help="display name, defaults to served ID")
    for name in ("model-version", "effort", "drafting", "strata-version", "engine-version"):
        parser.add_argument("--"+name, help="record observed setting or unknown")
    for name in ("loops", "pictures"):
        parser.add_argument("--"+name, choices=("on", "off", "unknown"))


def settings(domain, smoke, context, windows, image, python, profile=frontier.PACK):
    need(type(context) is int and context > TOKENS, "Leave context space for the task and output")
    need(type(smoke) is bool and type(windows) is bool and re.fullmatch(r"sha256:[a-f0-9]{64}", image),
         "Invalid runtime contract")
    need(profile in catalog.TWO_ROUND, "Unknown two-round pack")
    items = scope.projects(domain, smoke, profile)
    order = legacy.schedule(items, smoke, profile, 1)
    # Preserve comparable runs when only the separate sanitizer diagnostic changed.
    source = legacy.source_id()
    code = {frontier.PACK: two_round_id(source), pilot.PACK: pilot_id(source),
            "challenge-6": pipeline_id(source), "challenge-6.1": revised_pipeline_id(source),
            "challenge-7": systems_id(source), "challenge-8-pilot": interaction_id(source),
            "challenge-8": composition_id(source), "challenge-8.1": revised_composition_id(source),
            catalog.STRESS: stress_id(source), catalog.REVISION: revision_id(source),
            catalog.CLARIFIED: source}.get(profile, scoring_id(source))
    tasks = [core.descriptor(t) for t in items]
    if profile != frontier.PACK:
        records = scope.metadata(profile)
        for task in tasks:
            task["contract"] = records[task["id"]]["contract"]
    scoring = {"primary": "round1"} if profile in catalog.COLLECTION else {}
    return dict(**scoring, version=VERSION, python=python, code=code, pack=profile,
                pack_code=collection.code_id(profile), image=image,
                smoke=smoke, ranked=profile in (frontier.PACK, *catalog.FULL_COLLECTIONS) and not smoke and domain == "all", domain=domain,
                tasks=tasks, schedule=order, repeats=1,
                generation_seeds=seeds.policy(order, "distinct"), retry_seed="repair-index-1-based",
                temperature=0.2, context=context, windows=windows, gpu_sampling="auto",
                telemetry="device-v1", round1=dict(max_tokens=TOKENS, timeout_s=SECONDS),
                round2=dict(max_tokens=None, deadline_s=catalog.recovery_seconds(profile), eligibility="strict-failure",
                            feedback="development-only", selection="first-strict-pass"))


def validate(m):
    p, card = m["protocol"], m["card"]
    need(re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_.-]*", m["label"]), "Invalid run label")
    need(set(card) == set(CARD) and card["context"] == p["context"] and
         date.fromisoformat(card["date"]).isoformat() == card["date"], "Invalid model card")
    for value in [m["model"], *(card[k] for k in CARD if k != "context")]:
        need(isinstance(value, str) and value.strip() and len(value) <= 160 and value.isprintable(),
             "Use short, nonempty model metadata without control characters")
    need(all(card[k] in ("on", "off", "unknown") for k in ("loops", "pictures")),
         "Invalid loops or pictures setting")
    expected = settings(p["domain"], p["smoke"], p["context"], p["windows"], p["image"], p["python"], p["pack"])
    need(fingerprint(p) == m["protocol_id"] == fingerprint(expected), "Wrong two-round protocol")


def match(m, reference):
    p = m["protocol"]
    full_pilot = (p["pack"] in (*catalog.PILOT_SIZES, "challenge-5-calibration") and
                  p["domain"] == "all" and not p["smoke"])
    need((p["ranked"] or full_pilot) and m["protocol_id"] == reference["protocol_id"],
         "Match requires the identical full two-round protocol")


def effort_pair(m, reference):
    """Match recorded variables only. This cannot attest to the server's behavior."""
    fixed = set(CARD) - {"effort", "date"}
    effort = {v["card"]["effort"].lower() for v in (m, reference)}
    return (len(effort) == 2 and "unknown" not in effort
            and m["model"] == reference["model"]
            and all(m["card"][k] == reference["card"][k] and
                    str(m["card"][k]).lower() != "unknown" for k in fixed))


def plan(args):
    from . import records, report

    need(re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_.-]*", args.label), "Use a simple run label")
    need(not args.effort_only or args.match, "An effort comparison needs --match")
    need(args.model, "Specify the exact served --model ID")
    ops.local_endpoint(args)
    ops.linux_engine()
    image = evaluate.image_id()
    collection.verify(image, args.profile)
    p = settings(args.domain, args.smoke, args.context, args.windows, image, platform.python_version(), args.profile)
    kind = "smoke" if args.smoke else "projects"
    root = {frontier.PACK: RUNS, pilot.PACK: PILOT_RUNS}.get(args.profile, COLLECTION_RUNS / args.profile)
    folder = root / f"{args.label}-{args.domain}-{kind}"
    archive = Path(str(folder) + ".zip")
    need(not folder.is_symlink() and not archive.exists() and not archive.is_symlink(),
         "Output already exists")
    card = {k: getattr(args, k) for k in CARD if k != "date"}
    card["model_name"] = card["model_name"] or args.model
    card["date"] = run.utc()[:10]
    if args.resume:
        need(folder.is_dir() and not (folder/"complete.json").exists(), "Resume only an incomplete run")
        old = read(folder/"manifest.json")
        card["date"] = old["card"]["date"]
    else:
        need(not folder.exists(), "Use a fresh label or explicitly resume")
    m = dict(label=args.label, model=args.model, base_url=args.base_url,
             card=card, protocol=p, protocol_id=fingerprint(p))
    validate(m)
    if args.resume:
        need(old == m, "Resume configuration differs")
        records.checkpoints(folder, m)
    if args.match:
        reference = report.load(args.match)[0]
        match(m, reference)
        if args.effort_only:
            need(effort_pair(m, reference), "Verify every model setting and change only reasoning effort")
        report.fresh(legacy.comparison_path(folder), [folder, args.match])
    return m, folder, archive
