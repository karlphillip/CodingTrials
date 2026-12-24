"""Version-specific commands. The outer launcher owns platform and path translation."""

import argparse
import os
import re
import shutil
import subprocess

from bench.grader import InfrastructureError
from engineering import evaluate
from tools import operations as ops
from tools.operations import need

from . import protocol, results, runner
from .catalog import CORE, DEV, TOTAL, suite


def parser(input_path):
    app = argparse.ArgumentParser(prog="codingtrials v3", description="CodingTrials v3 projects")
    cmds = app.add_subparsers(dest="action", required=True)
    cmds.add_parser("list", help="show project catalog and partitions")
    cmds.add_parser("prompt", help="show one model-facing prompt").add_argument("id")
    doctor = cmds.add_parser("doctor", help="validate installed image and v3 receipt")
    doctor.add_argument("--require-ready", action="store_true")
    setup = cmds.add_parser("setup", help="verify 64 control pairs on the existing worker")
    setup.add_argument("--jobs", type=int, default=2)
    native = cmds.add_parser("native-controls", help="trusted fixtures only, no receipt or inference")
    native.add_argument("--jobs", type=int, default=2)
    run = cmds.add_parser("run", help="run three trials or an unranked four-task smoke test")
    run.add_argument("label")
    for option in ("model","base-url","transport","quant","hardware","runtime"):
        env = "LEB_"+option.replace("-","_").upper()
        default = {"transport":"auto","base-url":None,"model":None}.get(option, "unknown")
        run.add_argument("--"+option, default=os.getenv(env) or default)
    run.add_argument("--context", type=int, default=os.getenv("LEB_CONTEXT") or "0")
    run.add_argument("--plan", action="store_true")
    run.add_argument("--match", type=input_path)
    run.add_argument("--smoke", action="store_true")
    run.add_argument("--resume", action="store_true")
    run.add_argument("--gpu", default="auto", help="auto (device 0), off, or a device index")
    status = cmds.add_parser("status", help="show saved progress without contacting a model or worker")
    status.add_argument("folder", nargs="?", type=input_path, help="run folder (default: active or latest)")
    status.add_argument("--watch", action="store_true", help="refresh until completion or interruption")
    status.add_argument("--interval", type=int, default=10, metavar="SECONDS", help="refresh period (default: 10)")
    status.add_argument("--json", action="store_true", help="one JSON object per snapshot")
    status.add_argument("--no-gpu", action="store_true", help="show only GPU samples saved by the runner")
    cmds.add_parser("report", help="verify saved evidence offline").add_argument("folder", type=input_path)
    pack = cmds.add_parser("pack", help="archive a verified folder")
    pack.add_argument("folder", type=input_path)
    pack.add_argument("--out", type=input_path, required=True)
    compare = cmds.add_parser("compare", help="paired comparison of verified full runs")
    compare.add_argument("left", type=input_path)
    compare.add_argument("right", type=input_path)
    compare.add_argument("--html", type=input_path)
    return app


def doctor(strict):
    route = ops.route(os.getenv("LEB_TRANSPORT") or "auto")
    state = dict(version=protocol.VERSION, code=protocol.code_id(), source=protocol.source_id(), transport=route,
                 worker=evaluate.IMAGE, verified_controls=0, issues=[])
    if route == "windows" and not shutil.which("node.exe"):
        state["issues"].append("Windows model transport needs node.exe.")
    try:
        ops.linux_engine()
        image = evaluate.image_id()
        state["image"] = image
        state["verified_controls"] = len(protocol.verify(image))
    except (OSError, ValueError, TypeError, KeyError, InfrastructureError, subprocess.SubprocessError) as e:
        state["issues"].append(str(e))
    state["ready"] = not state["issues"] and state["verified_controls"] == 64
    ops.emit(state)
    return int(strict and not state["ready"])


def main(argv, input_path):
    args = parser(input_path).parse_args(argv)
    ops.verify_sources()
    action = args.action
    if action == "list":
        for t in suite():
            print(f"{t.id}  {t.domain:9} {t.lang:3} {t.difficulty:12} {t.title}")
        print(f"64 projects · {DEV} development + {CORE-DEV} withheld + {TOTAL-CORE} stress each")
    elif action == "prompt":
        tasks = {t.id:t for t in suite()}
        need(args.id in tasks, "Unknown v3 task")
        print(tasks[args.id].prompt())
    elif action == "doctor":
        return doctor(args.require_ready)
    elif action in ("setup", "native-controls"):
        protocol.setup(action=="native-controls", args.jobs)
    elif action == "run":
        need(re.fullmatch("auto|off|[0-9]+", args.gpu), "Use --gpu auto, off or a device index.")
        runner.benchmark(args)
    elif action == "status":
        from tools import v3_status
        return v3_status.main(args)
    elif action == "report":
        m, _, stats = results.load(args.folder)
        print(results.lines(m, stats))
    elif action == "pack":
        results.pack(args.folder, args.out)
    elif action == "compare":
        ops.emit(results.compare(args.left, args.right, args.html))
    return 0
