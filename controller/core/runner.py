"""V3 session management. Model code is passed only to the isolated Docker worker."""

import json
import math
import shutil
import subprocess
import threading
import time
from decimal import Decimal, InvalidOperation

from bench.score import write_json
from bench.tasks import fingerprint
from engineering import evaluate, reporting, run
from tools import operations as ops
from tools.operations import need

from . import protocol


def sample_memory(executable, device):
    cmd = [executable, "-i", device, "--query-gpu=memory.used,memory.total",
           "--format=csv,noheader,nounits"]
    result = subprocess.run(cmd, check=True, capture_output=True, text=True, timeout=4)
    used, total = map(int, result.stdout.strip().split(","))
    if not 0 <= used <= total or total <= 0:
        raise ValueError("Invalid GPU memory counters")
    return used, total


class Memory:
    """Whole-device samples. Unavailable telemetry does not invalidate functional results."""

    def __init__(self, selection, start):
        self.tool = shutil.which("nvidia-smi") or shutil.which("nvidia-smi.exe")
        self.device = "0" if selection == "auto" else selection
        self.start = start
        self.stop = threading.Event()
        self.thread = None
        self.values = []
        self.reason = "disabled" if selection == "off" else ("unavailable" if not self.tool else None)

    def poll(self):
        while not self.stop.is_set():
            try:
                used, total = sample_memory(self.tool, self.device)
            except (OSError, ValueError, subprocess.SubprocessError):
                self.reason = "sampling_failed"
                return
            self.values.append([round(time.monotonic()-self.start, 4), used, total])
            self.stop.wait(5)

    def begin(self):
        if not self.reason:
            self.thread = threading.Thread(target=self.poll, daemon=True)
            self.thread.start()

    def finish(self):
        self.stop.set()
        if self.thread:
            self.thread.join()

    def data(self):
        return dict(device=self.device, reason=self.reason, samples=self.values.copy())


def numeric(t, raw):
    """Diagnostic counts for withheld results. Never include these in model feedback."""
    if raw["status"] != "ok":
        return {"status":raw["status"]}
    lines = raw["stdout"].splitlines()
    expected = t.expected[t.dev:]
    if len(lines) != len(expected):
        return {"status":"bad_output"}
    compared = wrong = shape = invalid = 0
    peak = None
    for line, target in zip(lines, expected):
        tokens = line.split()
        if len(tokens) != len(target)+1 or tokens[0] != str(len(target)):
            shape += 1
            continue
        for word, ref in zip(tokens[1:], target):
            try:
                if len(word) > 80 or not evaluate.NUMERIC.fullmatch(word):
                    raise ValueError()
                value = float(word)
                error = abs(value - ref)
                if not math.isfinite(error):
                    raise ValueError()
                if t.floating:
                    mismatch = error > 1e-6
                else:
                    # Preserve integer comparisons above binary64's exact range.
                    exact = Decimal(word)
                    mismatch = exact != ref
                    if mismatch and error == 0:
                        error = float(abs(exact-Decimal(ref)))
            except (ValueError, InvalidOperation, OverflowError):
                invalid += 1
                continue
            compared += 1
            wrong += int(mismatch)
            peak = error if peak is None else max(peak, error)
    return dict(status="ok", compared_values=compared, wrong_values=wrong, max_abs_error=peak,
                shape_mismatches=shape, invalid_values=invalid)


def trial(t, n, manifest, folder, cost):
    # The frozen two-stage selector commits the chosen answer before hidden batches.
    withheld = []
    def measured(job):
        raw = evaluate.docker(job, manifest["protocol"]["image"])
        if job["stdin"].count("\n") == len(t.cases)-t.dev:
            withheld.append((job["mode"], numeric(t, raw)))
        return raw

    row = run.trial(t, n, manifest, folder, measured, cost)
    row["numeric"] = {}
    for stage in ("direct", "assisted"):
        if stage == "assisted" and row["selected"] == "direct":
            row["numeric"][stage] = row["numeric"]["direct"]
            continue
        metrics = {}
        for mode in row[stage]["hidden"]["builds"]:
            actual, result = withheld.pop(0)
            need(actual == mode, "Incorrect numeric batch order")
            metrics[mode] = result
        row["numeric"][stage] = metrics
    need(not withheld, "Unaccounted hidden batch")
    return row


def execute(m, folder, projects, resume=False):
    from . import results
    protocol.validate_manifest(m)
    schedule = run.schedule(m)
    if resume:
        need(not (folder/"complete.json").exists(), "Already complete.")
        need(json.loads((folder/"manifest.json").read_text()) == m, "Resume configuration differs")
        rows = results.rows_from(folder)
        need([(r["id"], r["trial"]) for r in rows] == schedule[:len(rows)], "Wrong saved order")
        results.evidence(folder, m, rows, projects)
        for key, old in reporting.read_sessions(folder).items():
            if old["state"] == "active":
                ends = [r["clock"]["end_s"] for r in rows if r["clock"]["session"] == key]
                old.update(state="interrupted", active_s=max([old["active_s"], *ends]))
                write_json(folder/"sessions"/(key+".json"), old)
    else:
        folder.mkdir(parents=True, exist_ok=False)
        for name in ("answers", "decisions", "patches", "sessions", "development"):
            (folder/name).mkdir()
        write_json(folder/"manifest.json", m)
        rows = []
        run.save_rows(folder, rows)
    by_id = {t.id:t for t in projects}
    start = time.monotonic()
    key = f"{len(reporting.read_sessions(folder))+1:03}"
    path = folder/"sessions"/(key+".json")
    need(not path.exists(), "Duplicate session")
    memory = Memory(m["protocol"]["gpu_sampling"], start)
    session = dict(started_utc=run.utc(), resumed=resume, initial_rows=len(rows))

    def stamp(state):
        write_json(path, dict(session, state=state, rows=len(rows), at_utc=run.utc(),
                              active_s=round(time.monotonic()-start,6), gpu=memory.data()))

    stamp("active")
    memory.begin()
    try:
        for task_id, n in schedule[len(rows):]:
            t = by_id[task_id]
            print(f"[{len(rows)+1}/{len(schedule)}] {task_id} trial {n}", end=" ", flush=True)
            begin = time.monotonic()
            cost = dict(request_s=0.0, requests=0)
            record = trial(t, n, m, folder, cost)
            record["clock"] = dict(session=key, start_s=round(begin-start,6),
                                   end_s=round(time.monotonic()-start,6),
                                   fresh_calls=cost["requests"],
                                   fresh_generation_s=round(cost["request_s"],6))
            record["row_digest"] = fingerprint(record)
            rows.append(record)
            run.save_rows(folder, rows)
            stamp("active")
            print(record["direct"]["status"], "->", record["assisted"]["status"], flush=True)
        need(protocol.code_id() == m["protocol"]["code"], "Sources changed during run")
    except BaseException:
        memory.finish()
        stamp("interrupted")
        raise
    memory.finish()
    stamp("finished")
    return results.finish(folder, m, rows, projects)


def benchmark(args):
    from . import results
    m, projects, folder, archive = protocol.plan(args)
    p = m["protocol"]
    if args.plan:
        n = len(projects)*p["repeats"]
        ops.emit(dict(protocol=m["protocol_id"], label=m["label"], model=m["model"],
                      context=p["context"], smoke=p["smoke"], transport=ops.route(args.transport),
                      projects=len(projects), trials=p["repeats"], direct_budget=n,
                      repair_budget=n, requests_sent=0, output=str(folder)))
        return
    listing = ops.discover(args)
    models = [v for v in listing.get("data", []) if isinstance(v, dict) and v.get("id")==m["model"]]
    need(len(models)==1, "The exact model must be advertised once.")
    reported = models[0].get("context_length")
    if reported is not None:
        need(int(reported)==p["context"], "Server context differs from --context.")
    stats = execute(m, folder, projects, args.resume)
    print(results.lines(m, stats))
    results.pack(folder, archive)
    print("Private archive", archive)
