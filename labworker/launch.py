"""One disposable job. No network, host paths, targets or scores in the image."""

import json
import os
import resource
import signal
import subprocess
import sys
import tempfile
import time
from pathlib import Path

MAX_OUTPUT = 512 * 1024
CHECKED = (
    "-O1 -g1 -D_GLIBCXX_ASSERTIONS -fsanitize=address,undefined "
    "-fno-sanitize-recover=all -fno-omit-frame-pointer -fno-pie -no-pie"
)
RELEASE = "-O2 -DNDEBUG"
COMMON = "-Wall -Wextra -Wpedantic -Wshadow -fmax-errors=4"


def limits():
    for key, n in [
        (resource.RLIMIT_CORE, 0),
        (resource.RLIMIT_FSIZE, 32 << 20),
        (resource.RLIMIT_NOFILE, 128),
    ]:
        resource.setrlimit(key, (n, n))


def execute(args, folder, data, seconds, phase):
    env = dict(
        PATH=os.environ.get("PATH", "/usr/bin:/bin"),
        LANG="C",
        HOME=str(folder),
        OPENBLAS_NUM_THREADS="1",
        OMP_NUM_THREADS="1",
        OPENCV_FOR_THREADS_NUM="1",
        ASAN_OPTIONS="detect_leaks=0:halt_on_error=1",
        UBSAN_OPTIONS="halt_on_error=1",
    )
    start = time.monotonic()
    with tempfile.TemporaryFile() as out, tempfile.TemporaryFile() as err:
        p = subprocess.Popen(
            args,
            stdin=subprocess.PIPE,
            stdout=out,
            stderr=err,
            env=env,
            cwd=folder,
            preexec_fn=limits,
            start_new_session=True,
        )
        status = "ok"
        try:
            p.communicate(data.encode(), timeout=seconds)
        except subprocess.TimeoutExpired:
            status = phase + "_timeout"
        finally:
            try:
                os.killpg(p.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
            p.wait()
        out.seek(0)
        err.seek(0)
        body = out.read(MAX_OUTPUT + 1)
        message = err.read(8192).decode("utf-8", "replace")
        if status == "ok":
            if p.returncode:
                status = phase + "_error"
            elif len(body) > MAX_OUTPUT:
                status = "output_limit"
        if phase == "build" and status != "ok":
            message = (body.decode("utf-8", "replace")[-3500:] + "\n" + message).strip()
        message = message.replace(str(folder), ".")
        return dict(
            status=status,
            seconds=round(time.monotonic() - start, 6),
            details=message[:4096],
            stdout=body[:MAX_OUTPUT].decode("utf-8", "replace") if phase == "run" else "",
            exit_code=p.returncode,
        )


def run(job):
    files = job["files"]
    checked = job["mode"] == "checked"
    if job["mode"] not in ("release", "checked") or job["lang"] not in ("py", "cpp"):
        raise ValueError("bad mode or language")
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp)
        for name, src in files.items():
            path = Path(name)
            if path.is_absolute() or ".." in path.parts or path.as_posix() != name or not path.name:
                raise ValueError("invalid filename")
            (folder / path).parent.mkdir(exist_ok=True, parents=True)
            (folder / path).write_text(src, encoding="utf-8")
        if job["lang"] == "py":
            py = [sys.executable, "-I", "-B"]
            commands = [py + ["-m", "py_compile", *sorted(files)]]
            launch = py + ["main.py"]
        else:
            flags = COMMON + " " + (CHECKED if checked else RELEASE)
            if "CMakeLists.txt" in files:
                commands = [
                    [
                        "cmake",
                        "-G",
                        "Ninja",
                        "-S",
                        ".",
                        "-B",
                        "build",
                        "-DCMAKE_CXX_FLAGS=" + flags,
                    ],
                    ["cmake", "--build", "build", "--parallel", "2"],
                ]
                launch = ["./build/probe"]
            else:
                commands = [["g++", "-std=c++20", *flags.split(), "main.cpp", "-o", "probe"]]
                launch = ["./probe"]
        build = 0
        for cmd in commands:
            result = execute(cmd, folder, "", max(0.01, 55 - build), "build")
            build += result.pop("seconds")
            if result["status"] != "ok":
                return dict(result, build_s=build)
        result = execute(launch, folder, job["stdin"], 10, "run")
        result["run_s"] = result.pop("seconds")
        result["build_s"] = round(build, 6)
        return result


if __name__ == "__main__":
    print(json.dumps(run(json.load(sys.stdin)), allow_nan=False))
