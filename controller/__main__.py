"""CodingTrials benchmark controller command line."""

import argparse
import os
import subprocess
import sys

from codingtrials import input_path
from bench.grader import InfrastructureError
from engineering import evaluate
from tools import operations as ops

from .core import protocol as pack
from .rounds import config, protocol as rounds
from . import calibration, catalog, collection, dashboard, protocol, report, runner, scope, study, monitor, runtime
from .challenge import controls as challenge_controls


def parse(argv):
    app = argparse.ArgumentParser(prog="controller", description="CodingTrials benchmark controller")
    cmds = app.add_subparsers(dest="action", required=True)
    from . import threadcheck
    rounds.arguments(cmds, input_path)
    threadcheck.arguments(cmds.add_parser("threadcheck", help="check C++ concurrency with ThreadSanitizer"), input_path)
    audit = cmds.add_parser("audit", help="check 32 supplemental cases without changing Challenge 4 scores")
    audit.add_argument("folder", nargs="?", type=input_path, help="sealed full Challenge 4 run")
    audit.add_argument("--controls", action="store_true", help="check both solutions and faults in Docker")
    audit.add_argument("--replay", action="store_true", help="also replay passing answers in the original worker")
    audit.add_argument("--out", type=input_path, help="optional new JSON outside the run folder")
    listing = cmds.add_parser("list", help="preview the selection without a model or worker")
    listing.add_argument("--json", action="store_true")
    listing.add_argument("--profile", default="preview", choices=(*scope.PACKS, *scope.PROFILES),
                         help="Use challenge-9-pilot-r2.1 for 16 unranked projects with clarified prompts, challenge-9-pilot-r2 or challenge-9-pilot for earlier runs, challenge-8.1 for 32 projects with clarified prompts, challenge-8-pilot for calibration or challenge-6.1 for corrected Challenge 6. complete keeps the historical 88 projects")
    run = cmds.add_parser("run", help="run a historical profile with its original scoring rules")
    controls = cmds.add_parser("native-controls", help="test trusted bundled controls only, no receipt")
    setup = cmds.add_parser("setup", help="verify this pack on the installed Docker worker")
    setup.add_argument("--jobs", type=int, default=2)
    doctor = cmds.add_parser("doctor", help="verify the selected worker receipt")
    doctor.add_argument("--require-ready", action="store_true")
    for cmd in (run, controls, setup, doctor):
        cmd.add_argument("--profile", default="preview", choices=scope.RUNNABLE if cmd is run else scope.PACKS)
    for cmd in (listing, run):
        cmd.add_argument("--confirmation", action="store_true",
                         help="five repeats per project under a separate Challenge protocol")
    for cmd in (listing, run, controls):
        cmd.add_argument("--difficulty", type=str.lower, choices=catalog.LEVELS, action="append",
                         help="select one difficulty within this profile and domain")
        cmd.add_argument("--domain", action="append", metavar="NAME",
                         help="all (default), python, cpp, vision or graphics. Select by project domain")
        cmd.add_argument("--smoke", action="store_true", help="one unranked trial per selected domain")
    run.add_argument("label")
    for option in ("model", "base-url", "transport", "quant", "hardware", "runtime"):
        env = "LEB_" + option.replace("-", "_").upper()
        default = {"transport": "auto", "base-url": None, "model": None}.get(option, "unknown")
        run.add_argument("--" + option, default=os.getenv(env) or default)
    run.add_argument("--context", type=int, default=os.getenv("LEB_CONTEXT") or "0")
    run.add_argument("--gpu", default="auto")
    run.add_argument("--seed-policy", choices=("distinct", "omitted"), default="distinct",
                     help="use a fixed, distinct generation seed per project/repeat/stage (default), "
                          "or omit seeds under a separate protocol")
    run.add_argument("--budget", type=int, choices=protocol.BUDGETS,
                     help="unranked token-budget study on a Challenge pack")
    run.add_argument("--project", help="single project within the study domain, e.g. CG-032")
    run.add_argument("--telemetry", action="store_true", help="also sample RAM, GPU temperature and power")
    run.add_argument("--engine-log", type=input_path, help="annotate runtime with filtered engine startup fields")
    inspect = cmds.add_parser("inspect", help="read only the local model list and optional engine startup fields")
    config.connection(inspect, input_path)
    inspect.add_argument("--engine-log", type=input_path)
    status = cmds.add_parser("status", help="read saved progress and controller lock without inference")
    status.add_argument("folder", type=input_path)
    display_mode = status.add_mutually_exclusive_group()
    display_mode.add_argument("--tui", action="store_true", help="open the read-only Textual dashboard")
    display_mode.add_argument("--watch", action="store_true", help="refresh every five seconds until stopped")
    status.add_argument("--json", action="store_true")
    budgets = cmds.add_parser("budget-report", help="compare unranked runs that differ only by token cap")
    budgets.add_argument("folders", type=input_path, nargs="+")
    budgets.add_argument("--out", type=input_path, help="optional new JSON file outside the input runs")
    run.add_argument("--plan", action="store_true", help="verify controls without model requests")
    run.add_argument("--resume", action="store_true")
    run.add_argument("--match", type=input_path, help="require the same preview protocol and domain")
    cmds.add_parser("report", help="verify a preview run offline").add_argument("folder", type=input_path)
    archive = cmds.add_parser("pack", help="archive a verified preview run")
    archive.add_argument("folder", type=input_path)
    archive.add_argument("--out", type=input_path, required=True)
    compare = cmds.add_parser("compare", help="compare two completed runs with identical scope")
    compare.add_argument("left", type=input_path)
    compare.add_argument("right", type=input_path)
    display = cmds.add_parser("dashboard", help="export verified results as offline HTML and JSON")
    display.add_argument("folders", type=input_path, nargs="+", metavar="FOLDER")
    display.add_argument("--out", type=input_path, required=True, metavar="FILE.html")
    review = cmds.add_parser("calibrate", help="audit comparable results for saturation offline")
    review.add_argument("folders", type=input_path, nargs="+", metavar="FOLDER")
    review.add_argument("--out", type=input_path, metavar="FILE.json")
    args = app.parse_args(argv)
    if args.action in ("benchmark", "inspect"):
        try:
            config.resolve(args)
        except (ValueError, OSError) as exc:
            app.error(str(exc))
    if getattr(args, "confirmation", False) and (args.profile not in scope.CHALLENGES or args.profile not in scope.RUNNABLE or args.smoke):
        app.error("--confirmation requires a Challenge profile without --smoke")
    if args.action == "run":
        if args.budget and (args.profile not in scope.CHALLENGES or args.smoke or args.confirmation or args.match):
            app.error("--budget requires a Challenge profile without smoke, confirmation or match")
        if args.project is not None and not args.budget:
            app.error("--project requires --budget")
        if args.telemetry and args.gpu == "off":
            app.error("--telemetry requires GPU monitoring")
    if args.action == "status" and args.tui and args.json:
        app.error("Choose either --tui or --json")
    if hasattr(args, "domain") and args.action != "benchmark":
        if args.difficulty and len(args.difficulty) != 1:
            app.error("Specify --difficulty once")
        args.difficulty = args.difficulty[0] if args.difficulty else None
        if args.domain and len(args.domain) != 1:
            app.error("Specify --domain once, or omit it to run all domains")
        args.domain = scope.canonical(args.domain[0] if args.domain else "all")
    return args


def main(argv=None):
    try:
        args = parse(argv)
        ops.verify_sources()
        if args.action == "benchmark":
            from .rounds.runner import benchmark
            benchmark(args)
        elif args.action == "threadcheck":
            from .threadcheck import command
            command(args)
        elif args.action == "audit":
            from .audit import command
            command(args)
        elif args.action == "list":
            data = scope.inventory(args.domain, args.profile, args.smoke, args.confirmation, args.difficulty)
            if args.json:
                ops.emit(data)
            else:
                mode = "runnable" if data["runnable"] else "planned slots only"
                print(f"{scope.title(args.domain, args.profile)} · {args.profile} · {mode}")
                for task in data["tasks"]:
                    print(f"{task['id']:7} {task['domain']:26} {task.get('difficulty', ''):14} {task.get('title', '')}".rstrip())
                print(f"Projects {data['projects']} · repeats {data['repeats']} · trials {data['trials']}")
        elif args.action == "setup":
            collection.setup(args.jobs, args.profile)
        elif args.action == "doctor":
            return collection.doctor(args.require_ready, args.profile)
        elif args.action == "native-controls":
            items = scope.projects(args.domain, args.smoke, args.profile, args.difficulty)
            for i, t in enumerate(items, 1):
                if isinstance(t, scope.challenge.Challenge):
                    challenge_controls.control(t, evaluate.NATIVE)
                    result = "two solutions, starter and three faults OK"
                else:
                    pack.control(t, evaluate.NATIVE)
                    result = "reference and starter OK"
                print(f"[{i}/{len(items)}] {t.id} {result}", flush=True)
        elif args.action == "run":
            if args.engine_log:
                args.runtime = runtime.annotate(args.runtime, args.engine_log)
            runner.benchmark(args)
        elif args.action == "inspect":
            ops.local_endpoint(args)
            ops.emit(runtime.inspect(args))
        elif args.action == "budget-report":
            study.export(args.folders, args.out)
        elif args.action == "status":
            if args.tui:
                try:
                    from .live import LiveDashboard
                except ImportError as exc:
                    raise RuntimeError("Install requirements-monitor.txt in the controller Python environment") from exc
                LiveDashboard(args.folder).run()
            else:
                monitor.show(args.folder, args.watch, args.json)
        elif args.action in ("report", "pack") and rounds.is_current(args.folder):
            from .rounds import report as current
            if args.action == "pack":
                current.archive(args.folder, args.out)
            else:
                print(current.lines(current.load(args.folder)[2]))
        elif args.action == "compare" and (rounds.is_current(args.left) or rounds.is_current(args.right)):
            from .rounds.report import comparison
            ops.emit(comparison([args.left, args.right]))
        elif args.action == "report":
            manifest, _, stats = report.load(args.folder)
            print(report.lines(manifest, stats))
        elif args.action == "pack":
            report.archive(args.folder, args.out)
        elif args.action == "compare":
            ops.emit(report.compare(args.left, args.right))
        elif args.action == "calibrate":
            calibration.export(args.folders, args.out)
        elif args.action == "dashboard":
            if any(rounds.is_current(path) for path in args.folders):
                from .rounds.report import export
                export(args.folders, args.out)
            else:
                dashboard.export(args.folders, args.out)
            print("Dashboard", args.out)
            print("Dashboard data", args.out.with_suffix(".json"))
        return 0
    except (OSError, ValueError, TypeError, KeyError, RuntimeError, InfrastructureError,
            subprocess.SubprocessError) as exc:
        print(f"Stopped. {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
