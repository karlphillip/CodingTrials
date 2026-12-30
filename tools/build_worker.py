"""Build from the frozen worker recipe with the reviewed multi-architecture base."""

import argparse
from pathlib import Path
import re
import subprocess

from bench import grader
from engineering import evaluate

ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT / "tools/docker/Dockerfile"


def pinned_recipe(recipe, base):
    """Replace only the original FROM line. Fail closed if either recipe changes shape."""
    first, separator, body = recipe.partition(b"\n")
    if first != b"FROM debian:bookworm-slim" or not separator or not body:
        raise ValueError("Unexpected worker base image")
    if re.search(rb"(?im)^[ \t]*from[ \t]", body):
        raise ValueError("Unexpected additional worker stage")
    if not re.fullmatch(rb"FROM debian:bookworm-slim@sha256:[0-9a-f]{64}\n?", base):
        raise ValueError("Expected one digest-pinned Debian base")
    return base.rstrip(b"\n") + b"\n" + body


def build(*, pilot=False):
    if not pilot and any((ROOT / "checks").rglob("*.json")):
        raise ValueError("Restore the original worker image for the saved receipts.")
    context = ROOT / ("worker" if pilot else "labworker")
    tag = grader.IMAGE if pilot else evaluate.IMAGE
    recipe = pinned_recipe((context / "Dockerfile").read_bytes(), BASE.read_bytes())
    subprocess.run(["docker", "build", "--file", "-", "--tag", tag, str(context)],
                   input=recipe, check=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pilot", action="store_true", help="Build the archived v1 worker")
    args = parser.parse_args()
    tag = grader.IMAGE if args.pilot else evaluate.IMAGE
    images = subprocess.check_output(["docker", "image", "ls", "--quiet", "--no-trunc", tag])
    if images.strip():
        print(f"Keeping the existing {tag} image.")
        return
    build(pilot=args.pilot)


if __name__ == "__main__":
    try:
        main()
    except ValueError as exc:
        raise SystemExit(str(exc)) from exc
