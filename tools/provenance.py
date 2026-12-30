"""Identify the code at session start, even in a source distribution without Git."""
import hashlib
from pathlib import Path
import re
import subprocess


ROOT = Path(__file__).resolve().parents[1]


def revision(root=ROOT):
    release = hashlib.sha256((root / "SHA256SUMS").read_bytes()).hexdigest()
    result = dict(release_sha256=release, commit=None, dirty=None)
    if not (root / ".git").exists():
        return result

    def git(*args):
        return subprocess.check_output(
            ["git", "--no-optional-locks", *args], cwd=root, stderr=subprocess.DEVNULL,
            timeout=5, text=True, errors="replace").strip()

    try:
        if Path(git("rev-parse", "--show-toplevel")).resolve() == root.resolve():
            head = git("rev-parse", "--verify", "HEAD")
            if re.fullmatch(r"[a-f0-9]{40}(?:[a-f0-9]{24})?", head):
                result["commit"] = head
                result["dirty"] = bool(git("status", "--porcelain", "--untracked-files=no"))
    except (OSError, subprocess.SubprocessError):
        pass
    return result
