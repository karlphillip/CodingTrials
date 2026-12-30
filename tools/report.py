"""Generate a standalone dark HTML scorecard from a Challenge 4 trials.csv or compare several runs."""
import argparse
import csv
import json
import math
from pathlib import Path
import re
import sys

if not __package__:  # Also support python tools/report.py from any working directory.
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from controller import comparison
from controller.rounds.totals import counts
from tools import scorecard
from tools.report_parts import DOMAINS


COLUMNS = ["task", "round1", "round1_s", "round2_attempts", "round2_s", "final",
           "generation_s", "project_s", "round1_model_s", "round2_model_s"]
PORTABLE = COLUMNS + ["domain", "run_json"]
OUTCOMES = {"pass", "wrong_answer", "format_error", "build_error", "run_error",
            "build_timeout", "run_timeout", "output_limit", "bad_output", "generation_timeout",
            "truncated"}


def write_trials(path, rows, stats, domains):
    """Keep the original columns. Store run-level data once, outside the score totals."""
    metadata = {k: stats[k] for k in (
        "label", "model", "card", "protocol", "ranked", "smoke", "sessions", "elapsed_s",
        "active_s", "seed_unreported", "seed_mismatch", "telemetry", "framework_version", "revisions")}
    metadata["projects"] = len(rows)
    metadata["completion_tokens"] = stats.get("completion_tokens")
    with path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(PORTABLE)
        for i, row in enumerate(rows):
            writer.writerow([row["id"], row["direct"]["status"], row["round1_s"],
                             len(row["requests"])-1, row["round2_s"], row["assisted"]["status"],
                             sum(c["generation_s"] for c in row["requests"].values()),
                             row["round1_s"]+(row["round2_s"] or 0),
                             row["round1_model_s"], row["round2_model_s"], domains[row["id"]],
                             json.dumps(metadata, allow_nan=False, separators=(",", ":")) if not i else ""])


def check(valid, message):
    if not valid:
        raise ValueError(message)


def seconds(value):
    n = float(value)
    check(math.isfinite(n) and 0 <= n < 1e12, "Invalid duration")
    return n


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
    return dict(id=task, domain=domain, trial=1, round1_s=r1, round2_s=r2, round1_model_s=m1,
                round2_model_s=m2, retries=retries, direct=dict(status=first, solved=first == "pass"),
                assisted=dict(status=final, solved=final == "pass"))


def read_trials(path):
    trials, ids, metadata = [], set(), []
    with path.open(encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f, strict=True)
        check(reader.fieldnames is not None and len(set(reader.fieldnames)) == len(reader.fieldnames)
              and set(reader.fieldnames) in (set(COLUMNS), set(PORTABLE)), "Expected Challenge 4 trials.csv")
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
              and isinstance(run["revisions"], list) and len(run["revisions"]) == run["sessions"]
              and all(r is None or isinstance(r, dict) for r in run["revisions"]), "Invalid run metadata")
        check(type(run["ranked"]) is bool and type(run["smoke"]) is bool and
              (not run["ranked"] or (not run["smoke"] and len(trials) == 24)), "Invalid run scope")
        for key in ("elapsed_s", "active_s"):
            run[key] = seconds(run[key])
        check(isinstance(run["protocol"], str) and run["protocol"].strip(), "Missing protocol")
        check(isinstance(run["label"], str) and run["label"].strip(), "Missing run label")
        for value in (run.get("completion_tokens"), run["telemetry"].get("estimated_gpu_wh")):
            check(value is None or (type(value) in (int, float) and math.isfinite(value) and value >= 0),
                  "Invalid measurement")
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
        check(run["protocol"] == first["protocol"], "Benchmark protocols differ")
        check((run["ranked"], run["smoke"]) == (first["ranked"], first["smoke"]), "Benchmark scopes differ")
        check(run["card"].get("context") == first["card"].get("context"), "Context sizes differ")

    data = dict(runs=runs, csv=True)
    if len(known) == len(runs) and runs[0]["ranked"]:
        groups = runs[0]["domains"]
        check(len(groups) == 4 and all(g["projects"] == 6 for g in groups.values()),
              "Expected six projects per ranked domain")
        projects = [dict(id=t["id"], domain=t["domain"]) for t in runs[0]["trials"]]
        data["paired"] = comparison.analyze(dict(runs=runs, repeats=1, domains=groups, projects=projects))
    return data


def export(source, out):
    check(out.suffix.lower() == ".html", "Choose a new .html file")
    check(not any((p/"manifest.json").is_file() for p in out.resolve().parents),
          "Write outside the evidence folder")
    data = compare(source) if isinstance(source, (list, tuple)) else dict(runs=[read_trials(source)], csv=True)
    html = scorecard.render(data)
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("x", encoding="utf-8") as f:
        f.write(html)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    inputs = parser.add_mutually_exclusive_group(required=True)
    inputs.add_argument("csv", type=Path, nargs="?", help="single trials.csv")
    inputs.add_argument("--compare", metavar="CSV", action="extend", nargs="+", type=Path,
                        help="compare 2 to 26 results in input order, using the same project IDs")
    parser.add_argument("-o", "--out", type=Path, help="new .html file (default: reports/<name>.html)")
    args = parser.parse_args()
    name = args.csv.stem if args.csv else "comparison"
    if name == "trials":
        name = args.csv.resolve().parent.name or name
    out = args.out or Path("reports") / (name + ".html")
    try:
        export(args.compare or args.csv, out)
    except (OSError, ValueError, TypeError, KeyError, csv.Error, OverflowError, RecursionError) as exc:
        parser.error(str(exc))
    print("Report", out)


if __name__ == "__main__":
    main()
