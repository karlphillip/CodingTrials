"""Regenerate tracked runtime checksums. Review the diff before committing it."""

import hashlib
import sys
from pathlib import Path

root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root))
sys.dont_write_bytecode = True

from engineering.evaluate import code_id
from tools.operations import V2_RELEASE


def generate():
    if code_id() != V2_RELEASE:
        raise ValueError("Frozen task or evaluator files changed. Use a new protocol version.")
    files = [root / name for name in ("lab.py", "leb.py", "codingtrials.py", "codingtrials.cmd", "codingtrials.sh", "controller.cmd", "controller.sh")]
    for name in ("bench", "worker", "engineering", "labworker", "projects", "tools", "supplements", "controller", "domains"):
        files.extend(p for p in (root / name).rglob("*") if p.is_file() and "__pycache__" not in p.parts)
    return "".join(f"{hashlib.sha256(f.read_bytes()).hexdigest()}  {f.relative_to(root).as_posix()}\n"
                   for f in sorted(files))


if __name__ == "__main__":
    (root / "SHA256SUMS").write_text(generate(), encoding="utf-8", newline="\n")
