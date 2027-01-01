"""Extra ThreadSanitizer diagnostics for concurrent projects. Never affect scores."""

import argparse
from pathlib import Path
import re
import sys
import tempfile
import subprocess

from engineering import evaluate
from tools import tsan_launch
from tools.operations import need
from .collection_tasks import THREADED, PACK
from . import collection, composition, interactions, pipelines, revision, stress, systems

# A separate build is essential. AddressSanitizer cannot be combined with TSan.
PROJECT = """cmake_minimum_required(VERSION 3.19)
project(threadcheck LANGUAGES CXX)
add_executable(instrumented startup.cpp main.cpp)
target_compile_features(instrumented PRIVATE cxx_std_20)
target_compile_options(instrumented PRIVATE -O1 -g1 -fno-pie -fsanitize=thread -pthread)
target_link_options(instrumented PRIVATE -no-pie -fsanitize=thread -pthread -Wl,--wrap=__tsan_init)
configure_file(launch_tsan.py probe COPYONLY)
file(CHMOD "${CMAKE_CURRENT_BINARY_DIR}/probe" PERMISSIONS OWNER_READ OWNER_EXECUTE)
"""

# GCC calls __tsan_init from libtsan_preinit.o before constructors, then again
# from instrumented objects. Bracket only the first call. Avoid the sanitizer's
# write interceptor and instrumentation in this bootstrap function itself.
STARTUP = r"""#include <sys/syscall.h>
#include <unistd.h>

extern "C" void __real___tsan_init();
extern "C" __attribute__((no_sanitize_thread)) void __wrap___tsan_init() {
    static bool entered = false;
    if (entered) return __real___tsan_init();
    entered = true;
    constexpr char init[] = "CT-TSAN-INIT\n";
    constexpr char ready[] = "CT-TSAN-READY\n";
    if (syscall(SYS_write, STDERR_FILENO, init, sizeof(init)-1) != sizeof(init)-1) _exit(1);
    __real___tsan_init();
    if (syscall(SYS_write, STDERR_FILENO, ready, sizeof(ready)-1) != sizeof(ready)-1) _exit(1);
}
"""


def launcher_files():
    return {
        "startup.cpp": STARTUP,
        "launch_tsan.py": Path(tsan_launch.__file__).read_text(encoding="utf-8"),
    }


def diagnostics(result):
    details = result.get("details", "")
    match = re.match(r"TSan startup retries: (\d+) mapping, (\d+) SIGSEGV\n", details)
    if match:
        print(match[0].rstrip(), flush=True)
        details = details[match.end() :]
    # Saved submissions can write arbitrary bytes. Bound the excerpt and keep
    # control sequences out of the terminal. Never echo stdout or trace inputs.
    return "".join(c if c.isprintable() or c == "\n" else "?" for c in details[:1200]).strip()


def failure(label, result, status, details):
    code = result.get("exit_code")
    suffix = f", exit {code}" if code is not None else ""
    return f"{label} ({status}{suffix})" + ("\n" + details if details else "")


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


def verify_detector(result, label="known data race"):
    details = diagnostics(result)
    need(
        result["status"] == "run_error"
        and result.get("exit_code") == 66
        and "WARNING: ThreadSanitizer: data race" in details,
        failure(f"ThreadSanitizer failed its known-race control ({label})", result, result["status"], details),
    )
    print(f"ThreadSanitizer detected the {label}", flush=True)


def tasks(profile=PACK):
    groups = {g.PACK: g for g in (pipelines, pipelines.Revised, systems, interactions, composition, composition.Revised, stress, revision)}
    if profile in groups:
        group = groups[profile]
        items = [t for t in group.suite() if t.id in group.THREADED]
        need(tuple(t.id for t in items) == group.THREADED, "Thread check membership changed")
        return items
    need(profile == PACK, "Invalid threadcheck profile")
    from domains.cpp import frames, stealing, spsc, listeners

    items = [m.build() for m in (frames, stealing, spsc, listeners)]
    need(tuple(t.id for t in items) == THREADED, "Thread check membership changed")
    return items


def packet(t, src):
    job = t.packet(src, range(len(t.cases)), "release")
    if t.id in stress.THREADED:
        from domains.cpp.race_checks import instrument

        job["files"]["main.cpp"] = instrument(t.id, job["files"]["main.cpp"])
    job["files"].update(launcher_files())
    job["files"]["CMakeLists.txt"] = PROJECT
    return job


def negative_packet(t):
    # The intentionally unsafe implementation must fail with a real report.
    # Stop at the first access conflict before damaged containers can crash.
    from domains.cpp.race_checks import unlocked

    job = packet(t, unlocked(t))
    job["files"]["main.cpp"] += (
        '\nextern "C" const char* __tsan_default_options(){return "halt_on_error=1";}\n'
    )
    return job


def check_contention(t, runner):
    if t.id in (*stress.THREADED, *revision.THREADED):
        verify_detector(runner(negative_packet(t)), f"{t.id} race after removing locks")


def validate(t, label, result):
    details = diagnostics(result)
    grade = evaluate.judge(t, range(len(t.cases)), result)
    status = grade["status"]
    if result["status"] == "ok" and "ThreadSanitizer" in result.get("details", ""):
        status = "sanitizer_report"
    if status != "pass":
        if status == "wrong_answer":
            details = f"{len(grade['failed'])} of {len(t.cases)} traces disagreed."
        elif status == "bad_output":
            details = grade["diagnostic"]
        raise ValueError(
            failure(f"{t.id} {label} failed TSan or trace validation", result, status, details)
        )


def check(t, src, runner, label):
    validate(t, label, runner(packet(t, src)))
    print(f"{t.id} {label} passed ThreadSanitizer and all 28 traces", flush=True)


def compile_native(folder):
    for path, content in launcher_files().items():
        (Path(folder) / path).write_text(content, encoding="utf-8")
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
            "-Wl,--wrap=__tsan_init",
            "startup.cpp",
            "main.cpp",
            "-o",
            "instrumented",
        ],
        cwd=folder,
        check=True,
        timeout=55,
    )


def run_native(folder, data=""):
    run = subprocess.run(
        [sys.executable, "-I", "-B", "launch_tsan.py"],
        cwd=folder,
        input=data,
        text=True,
        capture_output=True,
        timeout=10,
    )
    return dict(
        status="run_error" if run.returncode else "ok",
        exit_code=run.returncode,
        stdout=run.stdout,
        details=run.stderr,
    )


def native_probe(job):
    with tempfile.TemporaryDirectory() as folder:
        for name, content in job["files"].items():
            (Path(folder) / name).write_text(content, encoding="utf-8")
        compile_native(folder)
        return run_native(folder, job["stdin"])


def native(repeats, profile=PACK):
    # No submission paths or sources accepted. Compile the two trusted controls once.
    with tempfile.TemporaryDirectory() as folder:
        (Path(folder) / "main.cpp").write_text(RACE, encoding="utf-8")
        compile_native(folder)
        verify_detector(run_native(folder))
    for t in tasks(profile):
        check_contention(t, native_probe)
        for name, src in (("primary", t.correct), ("alternate", t.controls["alternate"])):
            job = packet(t, src)
            with tempfile.TemporaryDirectory() as folder:
                for k, v in job["files"].items():
                    (Path(folder) / k).write_text(v, encoding="utf-8")
                compile_native(folder)
                for _ in range(repeats):
                    validate(t, name, run_native(folder, job["stdin"]))
                print(f"{t.id} {name} TSan OK, {repeats} x 28 traces", flush=True)


def isolated(folder, repeats, profile=PACK):
    from .rounds import records, report

    image = evaluate.image_id()
    collection.verify(image, profile)
    saved = {}
    if folder is not None:
        m = report.load(folder)[0]
        p = m["protocol"]
        need(
            p["pack"] == profile
            and p["image"] == image
            and p["domain"] in ("cpp", "all")
            and not p["smoke"],
            f"Choose a complete {profile} run including C++ on the original image",
        )
        saved = {item["id"]: item for item in records.checkpoints(folder, m, complete=True)}

    def worker(job):
        return evaluate.docker(job, image)

    selected = tasks(profile)
    test = packet(selected[0], selected[0].correct)
    test["files"] = {"main.cpp": RACE, "CMakeLists.txt": PROJECT, **launcher_files()}
    verify_detector(worker(test))
    for t in selected:
        check_contention(t, worker)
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
    parser.add_argument("--profile", choices=(PACK, pipelines.PACK, pipelines.Revised.PACK, systems.PACK, interactions.PACK, composition.PACK, composition.Revised.PACK, stress.PACK, revision.PACK), default=PACK)
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument(
        "--native",
        action="store_true",
        help="only bundled controls on a trusted Linux developer host",
    )
    modes.add_argument(
        "--replay", type=path, help="also check passing answers in the original Docker image"
    )
    parser.add_argument("--repeats", type=int, choices=range(1, 11), default=2)


def command(args):
    if args.native:
        native(args.repeats, args.profile)
    else:
        isolated(args.replay, args.repeats, args.profile)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    arguments(parser)
    command(parser.parse_args())
