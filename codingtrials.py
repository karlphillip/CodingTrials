#!/usr/bin/env python3
"""CodingTrials entry point. Keep the platform bridge outside the frozen evaluator."""

import argparse
import os
import platform
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.dont_write_bytecode = True
FORWARDED = (
    "LEB_BASE_URL", "LEB_API_KEY", "LEB_MODEL", "LEB_TRANSPORT", "LEB_CONTEXT",
    "LEB_QUANT", "LEB_RUNTIME", "LEB_HARDWARE",
)


def handoff(argv):
    """Use argv rather than a shell. Forward names, never credential values, on argv."""
    exe = shutil.which("wsl.exe")
    if not exe:
        raise RuntimeError("The v2 controller needs a Linux environment. Install WSL or run on Linux.")
    env = os.environ.copy()
    fields = [v for v in env.get("WSLENV", "").split(":") if v]
    known = {item.split("/")[0].upper() for item in fields}
    fields.extend(name + "/u" for name in FORWARDED if env.get(name) and name not in known)
    env["WSLENV"] = ":".join(fields)
    distro = env.get("CODINGTRIALS_DISTRO")
    command = [exe] + (["--distribution", distro] if distro else [])
    command.extend(["--cd", str(ROOT), "--exec", "python3", "-B", "codingtrials.py", *argv])
    return subprocess.call(command, env=env)


def input_path(raw):
    """Accept Windows drive paths and slash-separated Linux controller paths."""
    if os.environ.get("WSL_DISTRO_NAME") or "microsoft" in platform.release().lower():
        if len(raw) >= 3 and raw[0].isalpha() and raw[1] == ":" and raw[2] in "/\\":
            raw = subprocess.check_output(["wslpath", "-u", raw], text=True, timeout=10).rstrip("\n")
        elif not raw.startswith("/"):
            raw = raw.replace("\\", "/")
    return Path(raw)


def parser():
    app = argparse.ArgumentParser(description="CodingTrials · v2 by default, v3 for the 64-project suite")
    sub = app.add_subparsers(dest="action", required=True)
    sub.add_parser("v3", help="CodingTrials v3 (see v3 --help)")
    doctor = sub.add_parser("doctor", help="inspect the local environment without inference")
    doctor.add_argument("--require-ready", action="store_true", help="fail without verified controls")
    sub.add_parser("test", help="run unit and integration tests with fixtures")
    setup = sub.add_parser("setup", help="test and verify the Docker worker and controls")
    setup.add_argument("--reuse", type=input_path, help="verify and import a previous worker.json without rebuilding")
    sub.add_parser("controls", help="check the supplemental cases with trusted Docker controls")
    listing = sub.add_parser("list", help="list tasks and partition sizes")
    listing.add_argument("--track", choices=("projects", "functions", "all"), default="all")
    prompt = sub.add_parser("prompt", help="preview a single model-facing prompt")
    prompt.add_argument("id")
    models = sub.add_parser("models", help="list models on an explicitly selected local endpoint")
    run = sub.add_parser("run", help="evaluate one model and save a private results archive")
    for cmd in (models, run):
        cmd.add_argument("--base-url", default=os.getenv("LEB_BASE_URL") or None,
                         help="local http://127.0.0.1:PORT/v1 endpoint")
        cmd.add_argument("--transport", choices=("auto", "direct", "windows"),
                         default=os.getenv("LEB_TRANSPORT") or "auto")
    run.add_argument("label", help="unique output label")
    run.add_argument("--model", default=os.getenv("LEB_MODEL") or None)
    run.add_argument("--track", choices=("projects", "functions"), default="projects")
    run.add_argument("--context", type=int, default=os.getenv("LEB_CONTEXT") or "0")
    for name in ("quant", "hardware", "runtime"):
        run.add_argument("--" + name, default=os.getenv("LEB_" + name.upper()) or "unknown")
    run.add_argument("--match", type=input_path, help="require the same protocol as this completed run")
    run.add_argument("--resume", action="store_true", help="resume an interrupted run with identical settings")
    run.add_argument("--plan", action="store_true", help="verify the intended protocol without inference")
    sub.add_parser("report", help="verify and summarize a run").add_argument("folder", type=input_path)
    pack = sub.add_parser("pack", help="archive a verified run")
    pack.add_argument("folder", type=input_path)
    pack.add_argument("--out", type=input_path, required=True)
    compare = sub.add_parser("compare", help="compare two completed runs under the same protocol")
    compare.add_argument("left", type=input_path)
    compare.add_argument("right", type=input_path)
    compare.add_argument("--html", type=input_path)
    for name in ("coverage", "vision"):
        audit = sub.add_parser(name, help="validate or replay a separate unscored diagnostic")
        audit.add_argument("folder", type=input_path)
        audit.add_argument("--replay", action="store_true", help="execute saved submissions in Docker")
        audit.add_argument("--out", type=input_path, help="new JSON file outside the repository")
    paired = sub.add_parser("compare-coverage", help="compare two supplemental receipts")
    paired.add_argument("left", type=input_path)
    paired.add_argument("right", type=input_path)
    return app


def main(argv=None):
    raw = sys.argv[1:] if argv is None else argv
    try:
        if os.name == "nt":
            return handoff(raw)
        if sys.version_info < (3, 11) or platform.system() not in ("Linux", "Darwin"):
            raise RuntimeError("Use Python 3.11+ on Linux, WSL or macOS.")
        os.chdir(ROOT)
        from bench.grader import InfrastructureError
        from tools import operations
        try:
            if raw[:1] == ["v3"]:
                from controller.core import cli as v3_cli
                return v3_cli.main(raw[1:], input_path)
            return operations.dispatch(parser().parse_args(raw))
        except InfrastructureError as e:
            raise RuntimeError(str(e)) from e
    except (OSError, ValueError, TypeError, KeyError, RuntimeError, subprocess.SubprocessError) as e:
        print(f"Stopped. {e}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
