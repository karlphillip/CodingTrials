#!/usr/bin/python3 -I
"""Run the adjacent instrumented binary within the worker's existing timeout."""

import re
import shutil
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
READY = b"CT-TSAN-READY\n"


def collision(code, out, err):
    # TSan's default exit code 66 is also used for actual races. Require the
    # entire diagnostic, no progress marker, no additional report and no output.
    return code == 66 and not out and MAPPING.fullmatch(err) is not None


def main():
    program = Path(__file__).resolve().with_name("instrumented")
    inputs = sys.stdin.buffer.read()
    # Spool output under the worker's file size limit. Retain the same process
    # group and single outer deadline for all starts combined.
    for attempt in range(1, MAX_STARTS + 1):
        with tempfile.TemporaryFile() as out, tempfile.TemporaryFile() as err:
            result = subprocess.run([program], input=inputs, stdout=out, stderr=err)
            out.seek(0)
            err.seek(0)
            first = err.read(256)
            if collision(result.returncode, out.read(1), first):
                if attempt < MAX_STARTS:
                    continue
                print(
                    f"ThreadSanitizer could not start after {attempt} address layout conflicts.",
                    file=sys.stderr,
                )
            elif attempt > 1:
                print(f"TSan layout retries: {attempt - 1}", file=sys.stderr)

            # A ready marker precedes all ordinary application code. Even an
            # identical message printed by the application is never retried.
            started = first.startswith(READY)
            err.seek(len(READY) if started else 0)
            out.seek(0)
            shutil.copyfileobj(err, sys.stderr.buffer)
            shutil.copyfileobj(out, sys.stdout.buffer)
            if result.returncode < 0:
                print(f"Instrumented process stopped by signal {-result.returncode}.", file=sys.stderr)
                return 128 - result.returncode
            if result.returncode == 0 and not started:
                print("Missing ThreadSanitizer startup marker.", file=sys.stderr)
                return 1
            return result.returncode


if __name__ == "__main__":
    sys.exit(main())
