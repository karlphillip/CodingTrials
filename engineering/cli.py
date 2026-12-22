import argparse
import json
import math
import os
import subprocess
from pathlib import Path

from bench.grader import InfrastructureError

from . import evaluate, reporting, run, tasks, transport

SEED = 20261221
SMOKE = {"py01", "cp03", "cv06", "cg06"}


def main(argv=None):
    parser = argparse.ArgumentParser(description="Local Engineering Benchmark 2")
    commands = parser.add_subparsers(dest="command", required=True)
    ls = commands.add_parser("list")
    prompt = commands.add_parser("prompt")
    prompt.add_argument("id")
    ver = commands.add_parser("verify", help="Only trusted controls, no inference")
    ver.add_argument("--docker", action="store_true")
    ver.add_argument("--out", type=Path)
    mdl = commands.add_parser("models")
    start = commands.add_parser(
        "run", help="Docker-only model evaluation with a matching control receipt"
    )
    for p in (ls, ver, start):
        p.add_argument(
            "--track",
            choices=["projects", "functions"] + ([] if p == start else ["all"]),
            default="projects" if p == start else "all",
        )
    for p in (ver, start):
        p.add_argument("--seed", type=int, default=SEED)
    for p in (mdl, start):
        p.add_argument("--base-url", default=os.getenv("LEB_BASE_URL", "http://127.0.0.1:47831/v1"))
        p.add_argument(
            "--windows", action="store_true", help="Use WSL node.exe to reach Windows loopback"
        )
    start.add_argument("--model", required=True)
    start.add_argument("--out", type=Path, required=True)
    start.add_argument("--checks", type=Path, default=Path("checks/worker.json"))
    start.add_argument("--smoke", action="store_true", help="Four functions only, unranked")
    start.add_argument("--direct-only", action="store_true")
    start.add_argument("--resume", action="store_true")
    start.add_argument("--max-tokens", type=int, default=8192)
    start.add_argument("--timeout", type=int, default=300)
    start.add_argument("--temperature", type=float, default=0)
    start.add_argument("--context", type=int, default=0)
    start.add_argument("--repeats", type=int, default=1)
    start.add_argument("--label")
    for key in ("quant", "hardware", "runtime"):
        start.add_argument("--" + key, default="unspecified")
    for name in ("report", "pack"):
        cmd = commands.add_parser(name)
        cmd.add_argument("folder", type=Path)
        if name == "pack":
            cmd.add_argument("--out", type=Path, required=True)
    pair = commands.add_parser("compare")
    pair.add_argument("--html", type=Path, help="Save a new standalone comparison report")
    pair.add_argument("left", type=Path)
    pair.add_argument("right", type=Path)
    args = parser.parse_args(argv)
    action = args.command
    try:
        if action == "compare":
            print(json.dumps(reporting.compare(args.left, args.right, args.html), indent=2))
        elif action == "report":
            m, _, stats = reporting.load(args.folder)
            print(reporting.lines(m, stats))
        elif action == "pack":
            reporting.archive(args.folder, args.out)
            print("Saved", args.out)
        elif action == "models":
            print(
                json.dumps(
                    transport.request(args.base_url.rstrip("/"), args.windows, "models", 20),
                    indent=2,
                )
            )
        else:
            name = getattr(args, "track", "all")
            tracks = ["projects", "functions"] if name == "all" else [name]
            suite = [t for k in tracks for t in tasks.suite(k, getattr(args, "seed", SEED))]
            if action == "list":
                for t in suite:
                    print(
                        f"{t.id} {t.lang:3} {t.domain:9} {t.dev:2} dev + {len(t.cases) - t.dev:2} withheld  {t.title}"
                    )
            elif action == "prompt":
                print({t.id: t for t in suite}[args.id].prompt())
            elif action == "verify":
                evaluate.verify(
                    suite,
                    args.seed,
                    evaluate.image_id() if args.docker else evaluate.NATIVE,
                    args.out,
                )
            elif action == "run":
                args.base_url = args.base_url.rstrip("/")
                transport.check_url(args.base_url, args.windows)
                if (
                    not args.model.strip()
                    or min(args.timeout, args.repeats, args.max_tokens) < 1
                    or args.context < 0
                    or not math.isfinite(args.temperature)
                    or not 0 <= args.temperature <= 2
                ):
                    raise ValueError("Invalid model or sampling parameters")
                if args.smoke:
                    if args.track != "functions":
                        raise ValueError("Use --track functions --smoke. Keep the projects fresh.")
                    suite = [t for t in suite if t.id in SMOKE]
                image = evaluate.image_id()
                info = evaluate.verified(args.checks, suite, args.seed, image)
                m = run.manifest_for(args, info, image)
                result = run.execute(
                    m, args.out, suite, args.resume, lambda job: evaluate.docker(job, image)
                )
                print(reporting.lines(m, result))
    except (
        OSError,
        ValueError,
        TypeError,
        KeyError,
        InfrastructureError,
        subprocess.SubprocessError,
    ) as e:
        parser.exit(2, f"Stopped. {e}\n")
