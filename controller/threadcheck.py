"""Extra ThreadSanitizer diagnostics for Challenge 5. Never affect scores."""

import argparse
from pathlib import Path
import tempfile
import subprocess

from engineering import evaluate
from tools.operations import need
from .collection_tasks import THREADED, PACK
from . import collection

# A separate build is essential. AddressSanitizer cannot be combined with TSan.
PROJECT = """cmake_minimum_required(VERSION 3.16)
project(threadcheck LANGUAGES CXX)
add_executable(probe main.cpp)
target_compile_features(probe PRIVATE cxx_std_20)
target_compile_options(probe PRIVATE -O1 -g1 -fno-pie -fsanitize=thread -pthread)
target_link_options(probe PRIVATE -no-pie -fsanitize=thread -pthread)
"""


# This bundled diagnostic has no happens-before edge between the writes.
# Require an actual race report, so a missing runtime cannot look like success.
RACE = """#include <thread>
int count;
int main() {
    std::thread writer([] { ++count; });
    ++count;
    writer.join();
}
"""


def verify_detector(status, details):
    need(
        status == "run_error" and "ThreadSanitizer: data race" in details,
        "ThreadSanitizer failed its known-race control: " + details[:600],
    )
    print("ThreadSanitizer detected the known data race", flush=True)


def tasks():
    from domains.cpp import frames, stealing, spsc, listeners

    items = [m.build() for m in (frames, stealing, spsc, listeners)]
    need(tuple(t.id for t in items) == THREADED, "Thread check membership changed")
    return items


def packet(t, src):
    job = t.packet(src, range(len(t.cases)), "release")
    job["files"]["CMakeLists.txt"] = PROJECT
    return job


def check(t, src, runner, label):
    result = runner(packet(t, src))
    grade = evaluate.judge(t, range(len(t.cases)), result)
    need(
        grade["status"] == "pass" and "ThreadSanitizer" not in result.get("details", ""),
        f"{t.id} {label} failed TSan or trace validation ({grade['status']})",
    )
    print(f"{t.id} {label} passed ThreadSanitizer and all 28 traces", flush=True)


def compile_native(folder):
    subprocess.run(
        [
            "g++",
            "-std=c++20",
            "-O1",
            "-g1",
            "-fno-pie",
            "-no-pie",
            "-pthread",
            "-fsanitize=thread",
            "main.cpp",
            "-o",
            "probe",
        ],
        cwd=folder,
        check=True,
        timeout=55,
    )


def native(repeats):
    # No submission paths or sources accepted. Compile the two trusted controls once.
    with tempfile.TemporaryDirectory() as folder:
        (Path(folder) / "main.cpp").write_text(RACE, encoding="utf-8")
        compile_native(folder)
        result = subprocess.run(["./probe"], cwd=folder, text=True, capture_output=True, timeout=10)
        verify_detector("run_error" if result.returncode else "ok", result.stderr)
    for t in tasks():
        for name, src in (("primary", t.correct), ("alternate", t.controls["alternate"])):
            job = packet(t, src)
            with tempfile.TemporaryDirectory() as folder:
                for k, v in job["files"].items():
                    (Path(folder) / k).write_text(v, encoding="utf-8")
                compile_native(folder)
                for _ in range(repeats):
                    run = subprocess.run(
                        ["./probe"],
                        cwd=folder,
                        input=job["stdin"],
                        text=True,
                        capture_output=True,
                        timeout=10,
                    )
                    need(
                        run.returncode == 0 and "ThreadSanitizer" not in run.stderr,
                        f"{t.id} {name} ThreadSanitizer failed or unavailable: {run.stderr[:600]}",
                    )
                    grade = evaluate.judge(t, range(28), dict(status="ok", stdout=run.stdout))
                    need(grade["status"] == "pass", f"{t.id} {name} trace failure")
                print(f"{t.id} {name} TSan OK, {repeats} x 28 traces", flush=True)


def isolated(folder, repeats):
    from .rounds import records, report

    image = evaluate.image_id()
    collection.verify(image, PACK)
    saved = {}
    if folder is not None:
        m = report.load(folder)[0]
        p = m["protocol"]
        need(
            p["pack"] == PACK
            and p["image"] == image
            and p["domain"] in ("cpp", "all")
            and not p["smoke"],
            "Choose a complete Challenge 5 run including C++ on the original image",
        )
        saved = {item["id"]: item for item in records.checkpoints(folder, m, complete=True)}

    def worker(job):
        return evaluate.docker(job, image)

    selected = tasks()
    test = packet(selected[0], selected[0].correct)
    test["files"] = {"main.cpp": RACE, "CMakeLists.txt": PROJECT}
    result = worker(test)
    verify_detector(result["status"], result.get("details", ""))
    for t in selected:
        for _ in range(repeats):
            check(t, t.correct, worker, "primary")
            check(t, t.controls["alternate"], worker, "alternate")
            if saved:
                attempt = saved[t.id]["attempts"][-1]
                if attempt["status"] != "pass":
                    print(t.id, "unsolved, no passing answer to replay")
                    continue
                files = t.parse(attempt["reply"]["content"])
                check(t, files, worker, "replay")


def arguments(parser, path=Path):
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument(
        "--native", action="store_true", help="only bundled controls on a trusted Linux developer host"
    )
    modes.add_argument(
        "--replay", type=path, help="also check passing answers in the original Docker image"
    )
    parser.add_argument("--repeats", type=int, choices=range(1, 11), default=2)


def command(args):
    if args.native:
        native(args.repeats)
    else:
        isolated(args.replay, args.repeats)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    arguments(parser)
    command(parser.parse_args())
