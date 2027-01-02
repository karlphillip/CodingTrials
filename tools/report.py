"""Generate a standalone dark HTML scorecard from a two-round trials.csv or compare several runs."""
import argparse
import csv
import json
import math
from pathlib import Path
import re
import sys

if not __package__:  # Also support python tools/report.py from any working directory.
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from controller import catalog, comparison
from controller.rounds.totals import counts
from tools import scorecard, throughput
from tools.report_parts import DOMAINS, pack_title


COLUMNS = ["task", "round1", "round1_s", "round2_attempts", "round2_s", "final",
           "generation_s", "project_s", "round1_model_s", "round2_model_s"]
PORTABLE = COLUMNS + ["domain", "run_json"]
ROUND_FIELDS = [f"round{n}_{field}" for n in (1, 2)
                for field in ("completion_tokens", "tok_s", "drafts_offered", "drafts_accepted")]
MEASURED = PORTABLE + ROUND_FIELDS + ["requests_json"]
OUTCOMES = {"pass", "wrong_answer", "format_error", "build_error", "run_error",
            "build_timeout", "run_timeout", "output_limit", "bad_output", "generation_timeout",
            "truncated"}


def round_fields(calls):
    return [v for group in throughput.rounds(calls) for v in group.columns()]


def write_trials(path, rows, stats, domains, *, mode="w"):
    """Keep the original columns. Store run-level data once, outside the score totals."""
    metadata = {k: stats[k] for k in (
        "label", "model", "card", "protocol", "ranked", "smoke", "sessions", "elapsed_s",
        "active_s", "seed_unreported", "seed_mismatch", "telemetry", "framework_version")}
    if "pack" in stats:
        metadata["pack"] = stats["pack"]
    if "hidden_rejections" in stats:
        metadata["hidden_rejections"] = stats["hidden_rejections"]
    metadata["revisions"] = stats.get("revisions", [])
    metadata["projects"] = len(rows)
    metadata["completion_tokens"] = stats.get("completion_tokens")
    with path.open(mode, newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(MEASURED)
        for i, row in enumerate(rows):
            calls = throughput.requests([row])
            writer.writerow([row["id"], row["direct"]["status"], row["round1_s"],
                             len(row["requests"])-1, row["round2_s"], row["assisted"]["status"],
                             sum(c["generation_s"] for c in row["requests"].values()),
                             row["round1_s"]+(row["round2_s"] or 0),
                             row["round1_model_s"], row["round2_model_s"], domains[row["id"]],
                             json.dumps(metadata, allow_nan=False, separators=(",", ":")) if not i else "",
                             *round_fields(calls),
                             json.dumps([c.portable() for c in calls], allow_nan=False, separators=(",", ":"))])


def check(valid, message):
    if not valid:
        raise ValueError(message)


def seconds(value):
    n = float(value)
    check(math.isfinite(n) and 0 <= n < 1e12, "Invalid duration")
    return n


def parse_requests(row, trial):
    calls = json.loads(row["requests_json"])
    check(isinstance(calls, list) and len(calls) == trial["retries"] + 1, "Wrong request count")
    for i, call in enumerate(calls):
        check(isinstance(call, dict) and type(call.get("round")) is int and
              call["round"] == (2 if i else 1) and call.get("status") in OUTCOMES, "Invalid request")
        if not i:
            check(call["status"] == trial["direct"]["status"], "Wrong opening outcome")
        check((call["status"] == "pass") == (i == len(calls)-1 and trial["assisted"]["solved"]),
              "Inconsistent recovery outcome")
        t = call.get("generation_s")
        check(type(t) in (float, int) and 0 <= t < 1e12, "Invalid request time")
        for field in ("prompt_tokens", "completion_tokens"):
            n = call.get(field)
            check(n is None or (type(n) is int and 0 <= n <= 2**53), "Invalid token count")
        check(not t or math.isfinite((call.get("completion_tokens") or 0) / t), "Invalid request rate")
        d = call.get("draft")
        if d is not None:
            check(isinstance(d, dict) and type(d.get("offered")) is int and type(d.get("accepted")) is int
                  and 0 <= d["accepted"] <= d["offered"] <= 2**53, "Invalid draft counters")
    check(math.isclose(calls[0]["generation_s"], trial["round1_model_s"], abs_tol=1e-6) and
          math.isclose(sum(c["generation_s"] for c in calls[1:]), trial["round2_model_s"] or 0, abs_tol=1e-6),
          "Inconsistent request times")
    trial["requests"] = {str(i): c for i, c in enumerate(calls, 1)}
    values = round_fields(throughput.requests([trial]))
    for field, value in zip(ROUND_FIELDS, values):
        if value is None:
            check(not row[field], "Unexpected round measurement")
        elif field.endswith("_tok_s"):
            check(float(row[field]) == value, "Inconsistent round rate")
        else:
            check(int(row[field]) == value, "Inconsistent round counters")


def parse_row(row):
    task = row["task"]
    check(re.fullmatch(r"(PY|CP|CV|CG)-[0-9]{3}", task), "Invalid project ID")
    domain = DOMAINS[task[:2]]
    check(row.get("domain", domain) == domain, "Wrong domain")
    first, final = row["round1"], row["final"]
    retries = int(row["round2_attempts"])
    check(first in OUTCOMES and final in ("pass", "deadline") and retries >= 0, "Invalid result")
    r1, m1 = seconds(row["round1_s"]), seconds(row["round1_model_s"])
    if first == "pass":
        check(final == "pass" and retries == 0 and not row["round2_s"] and not row["round2_model_s"],
              "Unexpected recovery after a pass")
        r2 = m2 = None
    else:
        r2, m2 = seconds(row["round2_s"]), seconds(row["round2_model_s"])
        check(retries or (final == "deadline" and m2 == 0), "Missing recovery attempt")
    check(math.isclose(seconds(row["project_s"]), r1 + (r2 or 0), abs_tol=1e-6) and
          math.isclose(seconds(row["generation_s"]), m1 + (m2 or 0), abs_tol=1e-6),
          "Inconsistent project times")
    trial = dict(id=task, domain=domain, trial=1, round1_s=r1, round2_s=r2, round1_model_s=m1,
                 round2_model_s=m2, retries=retries, direct=dict(status=first, solved=first == "pass"),
                 assisted=dict(status=final, solved=final == "pass"))
    if "requests_json" in row:
        parse_requests(row, trial)
    return trial


def read_trials(path):
    trials, ids, metadata = [], set(), []
    with path.open(encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f, strict=True)
        check(reader.fieldnames is not None and len(set(reader.fieldnames)) == len(reader.fieldnames)
              and set(reader.fieldnames) in (set(COLUMNS), set(PORTABLE), set(MEASURED)),
              "Expected two-round trials.csv")
        portable = "run_json" in reader.fieldnames
        for row in reader:
            check(None not in row and None not in row.values(), "Incomplete CSV row")
            check(row["task"] not in ids, "Duplicate project")
            trials.append(parse_row(row))
            ids.add(row["task"])
            if row.get("run_json"):
                metadata.append(json.loads(row["run_json"]))
    check(trials, "Empty results")
    if portable:
        check(len(metadata) == 1 and isinstance(metadata[0], dict), "Missing or duplicate run metadata")
        run = metadata[0]
        check(run["projects"] == len(trials), "Incomplete project set")
        check(isinstance(run["card"], dict) and isinstance(run["telemetry"], dict)
              and isinstance(run["revisions"], list)
              and (len(run["revisions"]) == run["sessions"] or ("requests" in trials[0] and not run["revisions"]))
              and all(r is None or isinstance(r, dict) for r in run["revisions"]), "Invalid run metadata")
        pack = run.get("pack")
        if pack not in catalog.COLLECTION:
            check("hidden_rejections" not in run, "Unexpected hidden rejection count")
        if pack in catalog.COLLECTION:
            from controller import collection_tasks, composition, interactions, pipelines, revision, stress, systems
            group = pipelines if pack in catalog.PIPELINES else collection_tasks
            if pack == systems.PACK:
                group = systems
            if pack == interactions.PACK:
                group = interactions
            if pack in catalog.COMPOSITIONS:
                group = composition
            if pack in catalog.REVISIONS:
                group = revision
            if pack == catalog.STRESS:
                group = stress
            all_ids = group.IDS
            selection = set(collection_tasks.Calibration.IDS) if pack == "challenge-5-calibration" else all_ids
            if run["smoke"]:
                selection = {min(t for t in selection if t.startswith(p)) for p in DOMAINS}
            prefixes = {t[:2] for t in ids}
            check(len(prefixes) in (1, 4) and ids == {t for t in selection if t[:2] in prefixes}
                  and run["ranked"] == (pack in catalog.FULL_COLLECTIONS and ids == all_ids),
                  f"Invalid {pack_title(run)} scope")
            rejected = run.get("hidden_rejections")
            check(type(rejected) is int and 0 <= rejected <= sum(1 + r["retries"] for r in trials),
                  "Invalid hidden rejection count")
        elif "pack" in run:
            check(pack == "challenge-5-pilot" and not run["ranked"], "Invalid pilot scope")
        check(type(run["ranked"]) is bool and type(run["smoke"]) is bool and
              (not run["ranked"] or (not run["smoke"] and len(trials) == (32 if pack in catalog.FULL_COLLECTIONS else 24))),
              "Invalid run scope")
        for key in ("elapsed_s", "active_s"):
            run[key] = seconds(run[key])
        check(isinstance(run["protocol"], str) and run["protocol"].strip(), "Missing protocol")
        check(isinstance(run["label"], str) and run["label"].strip(), "Missing run label")
        for value in (run.get("completion_tokens"), run["telemetry"].get("estimated_gpu_wh")):
            check(value is None or (type(value) in (int, float) and math.isfinite(value) and value >= 0),
                  "Invalid measurement")
        if "requests" in trials[0]:
            calls = throughput.requests(trials)
            total = sum(c.tokens for c in calls) if all(c.tokens is not None for c in calls) else None
            check(run.get("completion_tokens") == total, "Inconsistent run token total")
        run["interrupted"] = run["sessions"] > 1
    else:
        # Legacy CSV rows have project time only. Never substitute it for elapsed time.
        run = dict(label=path.stem, elapsed_s=None, active_s=None, protocol=None,
                   interrupted=False, ranked=False, smoke=False, card={}, telemetry={})
    groups = {name: counts([t for t in trials if t["domain"] == name])
              for name in sorted({t["domain"] for t in trials})}
    run.update(trials=trials, domains=groups, overall=counts(trials),
               requests=sum(1+t["retries"] for t in trials),
               expand_next=[k for k,g in groups.items() if run["ranked"] and g["final"] == g["projects"]])
    return run


def compare(sources):
    """Match CSV rows by ID. Protocol metadata is a claim, never evidence verification."""
    check(2 <= len(sources) <= 26, "--compare needs 2 to 26 different CSV files")
    runs, seen = [], set()
    for path in sources:
        stat = path.stat()
        key = stat.st_dev, stat.st_ino
        check(key not in seen, "Select different CSV files")
        seen.add(key)
        run = read_trials(path)
        if not run["protocol"] and path.stem == "trials":
            run["label"] = path.resolve().parent.name or path.stem
        runs.append(run)

    ids = {t["id"] for t in runs[0]["trials"]}
    check(all({t["id"] for t in r["trials"]} == ids for r in runs), "Project IDs differ across runs")
    known = [r for r in runs if r["protocol"]]
    for run in known[1:]:
        first = known[0]
        check(run["protocol"] == first["protocol"] and run.get("pack") == first.get("pack"),
              "Benchmark protocols differ")
        check((run["ranked"], run["smoke"]) == (first["ranked"], first["smoke"]), "Benchmark scopes differ")
        check(run["card"].get("context") == first["card"].get("context"), "Context sizes differ")

    data = dict(runs=runs, csv=True)
    if len(known) == len(runs) and runs[0]["ranked"]:
        groups = runs[0]["domains"]
        size = 8 if runs[0].get("pack") in catalog.FULL_COLLECTIONS else 6
        check(len(groups) == 4 and all(g["projects"] == size for g in groups.values()),
              f"Expected {size} projects per ranked domain")
        projects = [dict(id=t["id"], domain=t["domain"]) for t in runs[0]["trials"]]
        data["paired"] = comparison.analyze(dict(runs=runs, repeats=1, domains=groups, projects=projects))
    return data


def destination(out, suffix):
    check(out.suffix.lower() == suffix, f"Choose a new {suffix} file")
    check(not any((p/"manifest.json").is_file() for p in out.resolve().parents),
          "Write outside the evidence folder")


def export_csv(folder, out):
    """Verify a sealed two-round run and write a separate CSV, preserving all evidence."""
    from controller.rounds import report
    destination(out, ".csv")
    m, rows, stats = report.load(folder)
    domains = {t["id"]: t["domain"] for t in m["protocol"]["tasks"]}
    out.parent.mkdir(parents=True, exist_ok=True)
    write_trials(out, rows, stats, domains, mode="x")


def export(source, out):
    destination(out, ".html")
    data = compare(source) if isinstance(source, (list, tuple)) else dict(runs=[read_trials(source)], csv=True)
    html = scorecard.render(data)
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("x", encoding="utf-8") as f:
        f.write(html)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    inputs = parser.add_mutually_exclusive_group(required=True)
    inputs.add_argument("csv", type=Path, nargs="?", help="single trials.csv")
    inputs.add_argument("--export-csv", type=Path, metavar="RUN_FOLDER",
                        help="verify a complete two-round run and export a new throughput CSV")
    inputs.add_argument("--compare", metavar="CSV", action="extend", nargs="+", type=Path,
                        help="compare 2 to 26 results in input order, using the same project IDs")
    parser.add_argument("-o", "--out", type=Path, help="fresh .html or .csv file under reports/ by default")
    args = parser.parse_args()
    name = args.csv.stem if args.csv else "comparison"
    if name == "trials":
        name = args.csv.resolve().parent.name or name
    out = args.out or Path("reports") / (name + ".html")
    try:
        if args.export_csv:
            out = args.out or Path("reports") / (args.export_csv.resolve().name + ".csv")
            export_csv(args.export_csv, out)
            print("CSV", out)
            return
        export(args.compare or args.csv, out)
    except (OSError, ValueError, TypeError, KeyError, csv.Error, OverflowError, RecursionError) as exc:
        parser.error(str(exc))
    print("Report", out)


if __name__ == "__main__":
    main()
