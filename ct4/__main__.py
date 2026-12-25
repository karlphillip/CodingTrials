"""CodingTrials v4 preview command line."""

import argparse
import os
import subprocess
import sys

from codingtrials import input_path
from bench.grader import InfrastructureError
from engineering import evaluate
from tools import operations as ops
from v3 import protocol as pack

from . import calibration, dashboard, report, runner, scope
from .challenge import controls as challenge_controls


def parse(argv):
    app = argparse.ArgumentParser(prog="ct4", description="CodingTrials v4 preview")
    cmds = app.add_subparsers(dest="action", required=True)
    listing = cmds.add_parser("list", help="preview the selection without a model or worker")
    listing.add_argument("--json", action="store_true")
    listing.add_argument("--profile", default="preview", choices=(*scope.RUNNABLE, *scope.PROFILES),
                         help="preview, challenge and challenge-2 are runnable. Other profiles are planned slots")
    run = cmds.add_parser("run", help="benchmark all projects or one domain")
    controls = cmds.add_parser("native-controls", help="test trusted bundled controls only, no receipt")
    setup = cmds.add_parser("setup", help="verify this pack on the installed Docker worker")
    setup.add_argument("--jobs", type=int, default=2)
    doctor = cmds.add_parser("doctor", help="verify the selected worker receipt")
    doctor.add_argument("--require-ready", action="store_true")
    for cmd in (run, controls, setup, doctor):
        cmd.add_argument("--profile", default="preview", choices=scope.RUNNABLE)
    for cmd in (listing, run):
        cmd.add_argument("--confirmation", action="store_true",
                         help="five repeats per project under a separate Challenge protocol")
    for cmd in (listing, run, controls):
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
    display = cmds.add_parser("dashboard", help="export verified v3 or v4 results as offline HTML and JSON")
    display.add_argument("folders", type=input_path, nargs="+", metavar="FOLDER")
    display.add_argument("--out", type=input_path, required=True, metavar="FILE.html")
    review = cmds.add_parser("calibrate", help="audit comparable results for saturation offline")
    review.add_argument("folders", type=input_path, nargs="+", metavar="FOLDER")
    review.add_argument("--out", type=input_path, metavar="FILE.json")
    args = app.parse_args(argv)
    if getattr(args, "confirmation", False) and (args.profile not in scope.CHALLENGES or args.smoke):
        app.error("--confirmation requires a Challenge profile without --smoke")
    if hasattr(args, "domain"):
        if args.domain and len(args.domain) != 1:
            app.error("Specify --domain once, or omit it to run all domains")
        args.domain = scope.canonical(args.domain[0] if args.domain else "all")
    return args


def main(argv=None):
    try:
        args = parse(argv)
        ops.verify_sources()
        if args.action == "list":
            data = scope.inventory(args.domain, args.profile, args.smoke, args.confirmation)
            if args.json:
                ops.emit(data)
            else:
                mode = "runnable" if data["runnable"] else "planned slots only"
                print(f"{scope.title(args.domain, args.profile)} · {args.profile} · {mode}")
                for task in data["tasks"]:
                    print(f"{task['id']:7} {task['domain']:26} {task.get('title', '')}".rstrip())
                print(f"Projects {data['projects']} · repeats {data['repeats']} · trials {data['trials']}")
        elif args.action == "setup":
            if args.profile in scope.CHALLENGES:
                challenge_controls.setup(args.jobs, args.profile)
            else:
                pack.setup(jobs=args.jobs)
        elif args.action == "doctor":
            if args.profile in scope.CHALLENGES:
                return challenge_controls.doctor(args.require_ready, args.profile)
            from v3.cli import doctor
            return doctor(args.require_ready)
        elif args.action == "native-controls":
            items = scope.projects(args.domain, args.smoke, args.profile)
            for i, t in enumerate(items, 1):
                if args.profile in scope.CHALLENGES:
                    challenge_controls.control(t, evaluate.NATIVE)
                    result = "two solutions, starter and three faults OK"
                else:
                    pack.control(t, evaluate.NATIVE)
                    result = "reference and starter OK"
                print(f"[{i}/{len(items)}] {t.id} {result}", flush=True)
        elif args.action == "run":
            runner.benchmark(args)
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
