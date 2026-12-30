"""Grading stays on the host. A job holds source files and argument vectors only."""

import hashlib
import json
import math
import re
import subprocess
import uuid
from decimal import Decimal, InvalidOperation

from bench.grader import InfrastructureError
from bench.score import write_json
from bench.tasks import fingerprint
from labworker import launch

from .tasks import ROOT

IMAGE = "local-engineering-bench:2"
VERSION = "2.1.0"
RECEIPT = ROOT / "checks" / "v2.1" / "worker.json"
NATIVE = "native-controls-only"
NUMERIC = re.compile(r"[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][+-]?[0-9]+)?")


def code_id():
    files = [ROOT / "lab.py", ROOT / "labworker/Dockerfile", ROOT / "labworker/.dockerignore"]
    for component in ("bench", "worker", "engineering", "labworker", "projects"):
        files += [
            p for p in (ROOT / component).rglob("*") if p.is_file() and "__pycache__" not in p.parts
        ]
    return fingerprint(
        {str(f.relative_to(ROOT)): hashlib.sha256(f.read_bytes()).hexdigest() for f in files}
    )


def image_id():
    try:
        info = subprocess.run(
            ["docker", "image", "inspect", "--format", "{{.Id}}", IMAGE],
            check=True,
            capture_output=True,
            text=True,
            timeout=20,
        ).stdout.strip()
    except (OSError, subprocess.SubprocessError) as e:
        raise InfrastructureError("Build the version 2 worker first. See README.md.") from e
    if not re.fullmatch("sha256:[a-f0-9]{64}", info):
        raise InfrastructureError("Invalid Docker image ID")
    return info


def docker(job, image):
    if not re.fullmatch("sha256:[a-f0-9]{64}", image):
        raise InfrastructureError("An immutable Docker image is required")
    name = "leb2-" + uuid.uuid4().hex
    cmd = [
        "docker",
        "run",
        "--rm",
        "--pull=never",
        "--init",
        "--name",
        name,
        "-i",
        "--network=none",
        "--read-only",
        "--tmpfs",
        "/tmp:rw,exec,nosuid,nodev,size=384m,mode=1777",
        "--user",
        "65534:65534",
        "--pids-limit=96",
        "--cap-drop=ALL",
        "--security-opt=no-new-privileges",
        "--memory=1536m",
        "--memory-swap=1536m",
        "--cpus=2",
        "--log-driver=none",
        image,
    ]
    try:
        proc = subprocess.run(
            cmd, input=json.dumps(job, allow_nan=False).encode(), capture_output=True, timeout=85
        )
        if proc.returncode:
            raise InfrastructureError(f"Docker error {proc.returncode}: {proc.stderr[:500]!r}")
        result = json.loads(proc.stdout)
        if not isinstance(result, dict) or "status" not in result:
            raise ValueError("Missing worker status")
        return result
    except (subprocess.TimeoutExpired, KeyboardInterrupt):
        subprocess.run(["docker", "rm", "-f", name], timeout=15, capture_output=True)
        raise
    except (OSError, ValueError) as exc:
        raise InfrastructureError("Invalid worker I/O") from exc


def match(t, line, want):
    tokens = line.split()
    if not tokens or tokens[0] != str(len(want)) or len(tokens) != len(want) + 1:
        return False
    try:
        for text, ref in zip(tokens[1:], want):
            if len(text) > 80 or not NUMERIC.fullmatch(text):
                return False
            if not t.floating:
                if Decimal(text) != ref:
                    return False
            else:
                value = float(text)
                tol = 1e-6 * (1 + abs(ref)) if t.task else 1e-6
                if not math.isfinite(value) or abs(value - ref) > tol:
                    return False
                if t.id == "py06" and not (0 <= value < 360):
                    return False
        return True
    except (ValueError, InvalidOperation, OverflowError):
        return False


def judge(t, indices, record, public=False):
    mode_status = record["status"]
    if mode_status not in {
        "ok",
        "build_timeout",
        "run_timeout",
        "run_error",
        "build_error",
        "output_limit",
    }:
        raise InfrastructureError("Worker protocol failure")
    result = {k: record[k] for k in ("build_s", "run_s", "exit_code") if k in record}
    failed = list(indices)
    detail = record.get("details", "")
    if mode_status == "ok":
        lines = record["stdout"].splitlines()
        if len(lines) != len(indices):
            mode_status = "bad_output"
            detail = f"Expected {len(indices)} output lines. Received {len(lines)}."
        else:
            failed = [i for i, line in zip(indices, lines) if not match(t, line, t.expected[i])]
            mode_status = "wrong_answer" if failed else "pass"
            detail = ""
            if failed and public:
                i = failed[0]
                seen = lines[indices.index(i)].split()[1:]
                detail = (
                    f"Arguments {json.dumps(t.cases[i])[:900]}\nExpected {str(t.expected[i])[:500]}"
                    f"\nReceived [{' '.join(seen)[:500]}]"
                )
    if mode_status != "pass":
        result["diagnostic"] = detail[:1900] if public else detail[:450]
    return dict(result, status=mode_status, failed=failed)


def batch(t, files, runner, which, failure=None):
    if which not in ("development", "hidden"):
        raise ValueError("Unknown partition")
    public = which == "development"
    indices = {
        "development": range(t.dev),
        "hidden": range(t.dev, len(t.cases)),
    }[which]
    if failure or not files:
        return dict(status=failure or "format_error", failed=list(indices), builds={})
    builds = {}
    failed = set()
    status = "pass"
    for mode in t.modes:
        rec = runner(t.packet(files, indices, mode))
        result = judge(t, indices, rec, public)
        builds[mode] = result
        failed.update(result["failed"])
        if result["status"] != "pass" and status in ("pass", "wrong_answer"):
            status = result["status"]
    return dict(status=status, failed=sorted(failed), builds=builds)


def feedback(editable, dev):
    if dev["status"] == "pass":
        raise ValueError("No repair requested for a passing development suite")
    reason = dev["status"]
    extra = []
    for mode, body in dev["builds"].items():
        if body["status"] != "pass":
            extra.append(f"{mode} / {body['status']}\n{body['diagnostic']}")
    if not extra:
        extra = [
            "No complete submission was available. Check the requested output format and length."
        ]
    return (
        f"Development check failed ({reason}). "
        + "\n".join(extra)[:2400]
        + "\nRepair this failure and preserve all other behavior. Return the complete source in the "
        "original format for " + ", ".join(editable) + ". No commentary."
    )


def task_info(t):
    return dict(
        id=t.id,
        domain=t.domain,
        lang=t.lang,
        title=t.title,
        count=len(t.cases),
        dev=t.dev,
        editable=t.editable,
        prompt=fingerprint(t.prompt()),
        base=fingerprint(t.base),
        cases=fingerprint([t.cases, t.expected]),
        modes=t.modes,
    )


def control(t, image):
    # This is the one native call site. Source is always the bundled fixture.
    runner = launch.run if image == NATIVE else lambda job: docker(job, image)
    bad = {key: t.base[key] for key in t.editable}

    def run_pair(files, positive):
        checks = {}
        failures = []
        for part in ("development", "hidden"):
            checked = batch(t, files, runner, part)
            for build in checked["builds"].values():
                if (
                    build["status"] not in ("pass", "wrong_answer")
                    or build["failed"] != checked["failed"]
                ):
                    raise InfrastructureError(f"{t.id} invalid control in {part}: {checked}")
                build.pop("diagnostic", None)
            checks[part] = checked
            failures += checked["failed"]
        if bool(failures) == positive:
            raise InfrastructureError(f"{t.id} unexpected control result: {checks}")
        return dict(
            status="wrong_answer" if failures else "pass", failed=failures, partitions=checks
        )

    broken = run_pair(bad, False)
    good = run_pair(t.correct, True)
    failures = broken["failed"]
    if not t.task and not (
        0 not in failures
        and 1 in failures
        and all(i not in failures for i in range(8, 12))
        and 0 < sum(i >= t.dev for i in failures) <= len(t.cases) - t.dev - 5
    ):
        raise InfrastructureError(t.id + " requires passing and failing regressions")
    return dict(task=task_info(t), reference=good, baseline=broken)


def verify(tasks, seed, image, out):
    if out and out.exists():
        raise ValueError("Choose a new controls path")
    code = code_id()
    results = {}
    for i, t in enumerate(tasks, 1):
        print(f"[{i}/{len(tasks)}] {t.id}", end=" ", flush=True)
        results[t.id] = control(t, image)
        f = results[t.id]["baseline"]["failed"]
        print(f"reference {len(t.cases)}/{len(t.cases)}, baseline fails {len(f)}. OK", flush=True)
    if code_id() != code:
        raise ValueError("Source changed during verification")
    body = dict(version=VERSION, code=code, seed=seed, image=image, controls=results)
    if out:
        out.parent.mkdir(parents=True, exist_ok=True)
        write_json(out, dict(body, digest=fingerprint(body)))
    print(f"{len(tasks)}/{len(tasks)} verified control pairs. No inference.")
    return results


def verified(path, tasks, seed, image):
    bundle = json.loads(path.read_text())
    digest = bundle.pop("digest")
    if (
        image == NATIVE
        or digest != fingerprint(bundle)
        or bundle["version"] != VERSION
        or bundle["seed"] != seed
        or bundle["image"] != image
        or code_id() != bundle["code"]
    ):
        raise ValueError(
            "Control report mismatch. Verify these sources and seed in the same Docker image."
        )
    result = []
    for t in tasks:
        c = bundle["controls"].get(t.id)
        if (
            not c
            or c["task"] != task_info(t)
            or c["reference"]["status"] != "pass"
            or c["baseline"]["status"] != "wrong_answer"
        ):
            raise ValueError("Missing or inconsistent controls for " + t.id)
        result.append(dict(c["task"], baseline_failed=c["baseline"]["failed"]))
    return result
