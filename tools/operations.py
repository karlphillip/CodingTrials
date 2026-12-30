"""User workflow for LEB 2.1 and the shared worker."""

import hashlib
import json
import os
import platform
import re
import shutil
import subprocess
import sys
from pathlib import Path

from bench.grader import InfrastructureError
from engineering import cli, evaluate, reporting, run, tasks, transport
from tools import build_worker

ROOT = tasks.ROOT
CHECKS = evaluate.RECEIPT
RUNS = ROOT / "runs"
V2_RELEASE = "d3420018a5f322b02afb6c7f25eea543f72d940554efcfd255dbfce873c74600"
# RELEASE identifies the original shared worker in v3 and v4 manifests.
# Keep the controller sources byte-identical for Challenge 4's source fingerprint.
RELEASE = "9b792b091c733d3e8906fa9243bde3a44727a927c7d373a363d8fb1c1a581316"


def need(ok, message):
    if not ok:
        raise ValueError(message)


def emit(result):
    print(json.dumps(result, indent=2, allow_nan=False))


def verify_sources():
    for line in (ROOT / "SHA256SUMS").read_text(encoding="utf-8").splitlines():
        expected, name = line.split("  ", 1)
        need(hashlib.sha256((ROOT / name).read_bytes()).hexdigest() == expected,
             "Unexpected content in " + name)
    need(evaluate.code_id() == V2_RELEASE, "Frozen v2 code changed. Check the checkout and line endings.")


def suites():
    return tasks.suite("projects", cli.SEED) + tasks.suite("functions", cli.SEED)


def route(mode):
    need(mode in ("auto", "direct", "windows"), "Unknown transport")
    if mode == "auto":
        mode = "windows" if os.environ.get("WSL_DISTRO_NAME") or "microsoft" in platform.release().lower() else "direct"
    return mode


def local_endpoint(args):
    url = (args.base_url or "").rstrip("/")
    need(re.fullmatch(r"http://127\.0\.0\.1:[0-9]{1,5}/v1", url),
         "Set --base-url http://127.0.0.1:PORT/v1 using the actual local port.")
    args.windows = route(args.transport) == "windows"
    parts = transport.check_url(url, args.windows)
    need(parts.port, "Invalid local port")
    args.base_url = url


def ready_transport(args):
    if args.windows:
        need(shutil.which("node.exe"), "Windows transport needs node.exe on the controller PATH.")


def docker_output(*args):
    return subprocess.run(["docker", *args], check=True, stdout=subprocess.PIPE,
                          text=True, timeout=30).stdout.strip()


def linux_engine():
    need(shutil.which("docker"), "Docker CLI unavailable to the controller.")
    need(docker_output("info", "--format", "{{.OSType}}") == "linux",
         "Select a Docker engine running Linux containers.")


def doctor(strict):
    adapter = route(os.getenv("LEB_TRANSPORT") or "auto")
    data = dict(controller=platform.system(), python=platform.python_version(),
                distribution=os.environ.get("WSL_DISTRO_NAME"), transport=adapter,
                tools={k: bool(shutil.which(k)) for k in ("g++", "docker", "node.exe")},
                code=evaluate.code_id(), seed=cli.SEED, worker=evaluate.IMAGE,
                verified_controls=0, issues=[])
    if not data["tools"]["g++"]:
        data["issues"].append("Host fixture tests require g++ with C++20 and sanitizers.")
    if adapter == "windows" and not data["tools"]["node.exe"]:
        data["issues"].append("Windows model transport requires node.exe. Offline checks can still run.")
    try:
        linux_engine()
        data["image_id"] = evaluate.image_id()
    except (OSError, ValueError, InfrastructureError, subprocess.SubprocessError) as e:
        data["issues"].append(str(e))
    if CHECKS.is_file():
        try:
            raw = CHECKS.read_bytes()
            receipt = json.loads(raw)
            data["receipt_file_sha256"] = hashlib.sha256(raw).hexdigest()
            data["receipt_body_digest"] = receipt["digest"]
            data["receipt_image"] = receipt["image"]
            controls = evaluate.verified(CHECKS, suites(), cli.SEED, receipt["image"])
            data["receipt_tasks"] = len(controls)
            if "image_id" in data:
                need(data["image_id"] == receipt["image"], "Worker and receipt refer to different images.")
                data["verified_controls"] = len(controls)
        except (OSError, ValueError, KeyError, TypeError) as e:
            data["issues"].append("Invalid receipt. " + str(e))
    else:
        data["issues"].append("Missing checks/v2.1/worker.json. Run setup or restore the matching preflight receipt.")
    data["ready"] = not data["issues"] and data["verified_controls"] == 40
    emit(data)
    return int(strict and not data["ready"])


def test():
    # Fixtures run independently of the user's live endpoint and model choices.
    env = {k: v for k, v in os.environ.items() if not k.startswith("LEB_")}
    subprocess.run([sys.executable, "-B", "-m", "unittest", "discover", "-s", "controller/tests", "-t", ".", "-v"], check=True, env=env)


def setup(reuse=None):
    if reuse:
        need(reuse.is_file(), "No preflight receipt at that path.")
    test()
    linux_engine()
    images = docker_output("image", "ls", "--quiet", "--no-trunc", evaluate.IMAGE)
    if not images:
        need(not CHECKS.exists() and not reuse, "Restore the original worker image. No image rebuilt.")
        build_worker.build()
    image = evaluate.image_id()
    observed = docker_output("run", "--rm", "--pull=never", "--network=none", "--read-only",
                             "--cap-drop=ALL", "--user", "65534:65534", "--entrypoint",
                             "/usr/bin/sha256sum", image, "/opt/launch.py")
    need(observed.split()[:1] == [hashlib.sha256((ROOT / "labworker/launch.py").read_bytes()).hexdigest()],
         "Worker launcher differs from this release.")
    items = suites()
    if reuse:
        raw = reuse.read_bytes()
        evaluate.verified(reuse, items, cli.SEED, image)
        need(raw == reuse.read_bytes(), "Receipt changed during import.")
        if CHECKS.exists():
            need(raw == CHECKS.read_bytes(), "An existing receipt differs. Use a separate checkout.")
        else:
            CHECKS.parent.mkdir(parents=True, exist_ok=True)
            with CHECKS.open("xb") as file:
                file.write(raw)
    if CHECKS.exists():
        evaluate.verified(CHECKS, items, cli.SEED, image)
        print("Reused 40 verified controls.")
    else:
        evaluate.verify(items, cli.SEED, image, CHECKS)
        evaluate.verified(CHECKS, items, cli.SEED, image)
    print(f"Verified worker {image}. No model requests.")


def discover(args):
    ready_transport(args)
    return transport.request(args.base_url, args.windows, "models", 20)


def plan(args):
    local_endpoint(args)
    need(args.model and args.model.strip(), "Specify --model with the exact served ID.")
    need(args.context >= 0, "Context must be a nonnegative integer.")
    need(re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_.-]*", args.label), "Use a simple run label.")
    args.direct_only = args.smoke = False
    args.seed, args.temperature, args.max_tokens, args.timeout, args.repeats = cli.SEED, 0.0, 8192, 300, 1
    items = tasks.suite(args.track, args.seed)
    linux_engine()
    image = evaluate.image_id()
    info = evaluate.verified(CHECKS, items, args.seed, image)
    manifest = run.manifest_for(args, info, image)
    if args.match:
        baseline, _, _ = reporting.load(args.match)
        wrong = [k for k in sorted(set(baseline["protocol"]) | set(manifest["protocol"]))
                 if baseline["protocol"].get(k) != manifest["protocol"].get(k)]
        need(manifest["protocol_id"] == baseline["protocol_id"],
             "Incompatible baseline. Check " + ", ".join(wrong))
    out = RUNS / f"{args.label}-{args.track}"
    archive = Path(str(out) + ".zip")
    need(not archive.exists() and not out.is_symlink(), "Run output is already in use.")
    if args.resume:
        need(out.is_dir() and not (out / "complete.json").exists(), "Resume only an incomplete run.")
        need(json.loads((out / "manifest.json").read_text()) == manifest, "Resume configuration differs.")
    else:
        need(not out.exists(), "Use a new label or --resume for the same interrupted run.")
    return manifest, items, out, archive


def evaluate_model(args):
    manifest, items, out, archive = plan(args)
    if args.plan:
        emit(dict(protocol=manifest["protocol_id"], label=args.label, model=args.model,
                  track=args.track, tasks=len(items), transport=route(args.transport),
                  context=args.context, requests_sent=0))
        return
    listing = discover(args)
    need(isinstance(listing, dict) and isinstance(listing.get("data"), list)
         and any(isinstance(v, dict) and v.get("id") == args.model for v in listing["data"]),
         "The selected model ID was not advertised by the server.")
    image = manifest["protocol"]["image"]
    stats = run.execute(manifest, out, items, args.resume, lambda job: evaluate.docker(job, image))
    print(reporting.lines(manifest, stats))
    reporting.archive(out, archive)
    print(f"Saved private archive {archive}")


def supplemental(args):
    here = ROOT / "supplements"
    command = [sys.executable, "-I", "-B"]
    if args.action == "compare-coverage":
        subprocess.run(command + [str(here / "coverage_check.py"), "compare",
                                  str(args.left), str(args.right)], check=True)
        return
    if args.out:
        need(not args.out.exists() and args.out.parent.is_dir()
             and not args.out.resolve().is_relative_to(ROOT)
             and not args.out.resolve().is_relative_to(args.folder.resolve()),
             "Use a new JSON path outside the repository and the run.")
    need(not args.replay or args.out, "Specify --out for an offline replay.")
    if args.action == "coverage":
        command += [str(here / "coverage_check.py"), "replay" if args.replay else "check", str(args.folder)]
        if args.replay:
            command += ["--out", str(args.out)]
        else:
            need(not args.out, "Use --out only for coverage replay.")
        subprocess.run(command, check=True)
    else:
        command += [str(here / "leb_vision_audit.py"), str(args.folder)]
        if args.replay:
            command.append("--replay")
        result = subprocess.run(command, text=True, stdout=subprocess.PIPE, check=True)
        if args.out:
            json.loads(result.stdout)
            with args.out.open("x", encoding="utf-8") as file:
                file.write(result.stdout)
        print(result.stdout, end="")


def controls():
    from supplements import coverage_check as coverage
    from supplements import leb_vision_audit as vision
    from engineering import data
    linux_engine()
    image = evaluate.image_id()
    evaluate.verified(CHECKS, suites(), cli.SEED, image)
    jobs = {t.id: coverage.build(t) for t in tasks.suite("projects", cli.SEED)}
    meta = {"scenarios": {k: {"names": names, "modes": t.modes} for k, (t, names) in jobs.items()}}
    def worker(packet):
        return evaluate.docker(packet, image)
    coverage.control_phase(meta, jobs, worker)
    for key, cases in vision.fixtures().items():
        task = vision.cases_for(tasks.project(key, cli.SEED), cases, data)
        need(evaluate.batch(task, task.correct, worker, "hidden")["status"] == "pass",
             f"Failed supplemental vision control {key}")
    print("16 coverage pairs and both vision references passed. No model requests.")


def dispatch(args):
    verify_sources()
    action = args.action
    if action == "doctor":
        return doctor(args.require_ready)
    if action == "test":
        test()
    elif action == "setup":
        setup(args.reuse)
    elif action == "controls":
        controls()
    elif action == "models":
        local_endpoint(args)
        emit(discover(args))
    elif action == "run":
        evaluate_model(args)
    elif action in ("coverage", "vision", "compare-coverage"):
        supplemental(args)
    elif action == "report":
        manifest, _, stats = reporting.load(args.folder)
        print(reporting.lines(manifest, stats))
    elif action == "compare":
        emit(reporting.compare(args.left, args.right, args.html))
    elif action == "pack":
        reporting.archive(args.folder, args.out)
    elif action == "prompt":
        cli.main(["prompt", args.id])
    else:
        cli.main(["list", "--track", args.track])
    return 0
