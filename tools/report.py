"""Generate a portable Challenge 4 scorecard from trials.csv, using only Python."""
import argparse
import csv
import json
import math
from pathlib import Path
import re
import sys

if not __package__:  # Also support python tools/report.py from any working directory.
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from controller.rounds.totals import counts
from tools import scorecard


COLUMNS = ["task", "round1", "round1_s", "round2_attempts", "round2_s", "final",
           "generation_s", "project_s", "round1_model_s", "round2_model_s"]
PORTABLE = COLUMNS + ["domain", "run_json"]
DOMAINS = {"PY": "Python", "CP": "C++", "CV": "Vision", "CG": "Graphics"}
OUTCOMES = {"pass", "wrong_answer", "format_error", "build_error", "run_error",
            "build_timeout", "run_timeout", "output_limit", "bad_output", "generation_timeout",
            "truncated"}


def write_trials(path, rows, stats, domains):
    """Keep the original columns. Store run-level data once, outside the score totals."""
    metadata = {k: stats[k] for k in (
        "label", "model", "card", "protocol", "ranked", "smoke", "sessions", "elapsed_s",
        "active_s", "seed_unreported", "seed_mismatch", "telemetry", "framework_version", "revisions")}
    metadata["projects"] = len(rows)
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
    return dict(id=task, domain=domain, round1_s=r1, round2_s=r2, round1_model_s=m1,
                round2_model_s=m2, retries=retries, direct=dict(solved=first == "pass"),
                assisted=dict(solved=final == "pass"))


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


def export(source, out):
    check(out.suffix.lower() == ".html", "Choose a new .html file")
    check(not any((p/"manifest.json").is_file() for p in out.resolve().parents),
          "Write outside the evidence folder")
    run = read_trials(source)
    html = scorecard.render({"runs": [run], "csv": True})
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("x", encoding="utf-8") as f:
        f.write(html)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("csv", type=Path)
    parser.add_argument("-o", "--out", type=Path, help="new .html file (default: reports/<name>.html)")
    args = parser.parse_args()
    name = args.csv.stem
    if name == "trials":
        name = args.csv.resolve().parent.name or name
    out = args.out or Path("reports") / (name + ".html")
    try:
        export(args.csv, out)
    except (OSError, ValueError, TypeError, KeyError, csv.Error, OverflowError, RecursionError) as exc:
        parser.error(str(exc))
    print("Report", out)


if __name__ == "__main__":
    main()
