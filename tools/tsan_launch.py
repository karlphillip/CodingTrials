#!/usr/bin/python3 -I
"""Run the adjacent instrumented binary within the worker's existing timeout."""

import re
import shutil
import signal
import subprocess
import sys
import tempfile
from pathlib import Path

# On older libtsan, randomized shared libraries may occupy a reserved region.
# Some layouts have very few valid positions. Never relax ASLR or the sandbox.
MAX_STARTS = 128
MAPPING = re.compile(
    rb"FATAL: ThreadSanitizer: unexpected memory mapping 0x[0-9a-f]{1,16}-0x[0-9a-f]{1,16}\n?"
)
INIT = b"CT-TSAN-INIT\n"
READY = INIT + b"CT-TSAN-READY\n"


def startup_failure(code, out, err):
    # Older TSan can fault allocating its heap before checking the layout.
    # Require positive evidence that execution is inside the first __tsan_init.
    # Fail closed on missing markers, completed init, stdout or extra diagnostics.
    if out or not err.startswith(INIT):
        return None
    if code == -signal.SIGSEGV and err == INIT:
        return "segv"
    if code == 66 and MAPPING.fullmatch(err[len(INIT) :]):
        return "mapping"
    return None


def main():
    program = Path(__file__).resolve().with_name("instrumented")
    inputs = sys.stdin.buffer.read()
    retries = {"mapping": 0, "segv": 0}
    # Spool output under the worker's file size limit. Retain the same process
    # group and single outer deadline for all starts combined.
    for attempt in range(1, MAX_STARTS + 1):
        with tempfile.TemporaryFile() as out, tempfile.TemporaryFile() as err:
            result = subprocess.run([program], input=inputs, stdout=out, stderr=err)
            out.seek(0)
            err.seek(0)
            first = err.read(256)
            failure = startup_failure(result.returncode, out.read(1), first)
            if failure and attempt < MAX_STARTS:
                retries[failure] += 1
                continue
            if attempt > 1:
                print(
                    f"TSan startup retries: {retries['mapping']} mapping, {retries['segv']} SIGSEGV",
                    file=sys.stderr,
                    flush=True,
                )
            if failure:
                print(
                    f"ThreadSanitizer could not start after {attempt} attempts.",
                    file=sys.stderr,
                    flush=True,
                )
            started = first.startswith(READY)
            initializing = first.startswith(INIT) and not started
            marker = READY if started else INIT if initializing else b""
            err.seek(len(marker))
            out.seek(0)
            shutil.copyfileobj(err, sys.stderr.buffer)
            shutil.copyfileobj(out, sys.stdout.buffer)
            if result.returncode < 0:
                phase = "after TSan initialization" if started else "before the TSan entry marker"
                if initializing:
                    phase = "inside __tsan_init"
                print(
                    f"Instrumented process stopped by signal {-result.returncode} {phase}.",
                    file=sys.stderr,
                )
                return 128 - result.returncode
            if not started and not failure:
                print(
                    f"ThreadSanitizer initialization was not confirmed (child exit {result.returncode}).",
                    file=sys.stderr,
                )
                return 1
            if result.returncode and first == READY:
                print(
                    "Process exited after TSan initialization without a diagnostic.",
                    file=sys.stderr,
                )
            return result.returncode


if __name__ == "__main__":
    sys.exit(main())
