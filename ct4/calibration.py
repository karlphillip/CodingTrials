"""Offline difficulty audit. A screen for human review, never a change to scores."""

from collections import Counter
import json

from tools import operations as ops
from tools.operations import need

from . import dashboard

BUDGET = ("generation_timeout", "truncated")
STAGES = ("direct", "assisted")


def counts(trials, stage):
    statuses = Counter(t[stage]["status"] for t in trials)
    return dict(passed=statuses["pass"], trials=len(trials), statuses=dict(statuses),
                budget_misses=sum(statuses[k] for k in BUDGET))


def summarize(data):
    need(not data["smoke"], "Smoke runs are unranked")
    runs, repeats = data["runs"], data["repeats"]
    need(len(runs) >= 2, "Supply at least two comparable runs")
    models = [r["model"] for r in runs]
    need(len(set(models)) == len(models), "Use distinct served model IDs")
    confirm = len(models) >= 3 and repeats == 5
    totals = Counter()
    projects = []
    for project in data["projects"]:
        details = []
        for run in runs:
            trials = [t for t in run["trials"] if t["id"] == project["id"]]
            need(len(trials) == repeats, "Missing repeat")
            details.append({s: counts(trials, s) for s in STAGES})
        flags = []
        for stage in STAGES:
            if all(item[stage]["passed"] == repeats for item in details):
                flags.append(stage + "_perfect")
            if any(item[stage]["budget_misses"] for item in details):
                flags.append(stage + "_budget")
        if "direct_perfect" in flags:
            flags.append("review_for_saturation" if confirm else "screen_only")
        if all(item["assisted"]["passed"] == 0 for item in details):
            flags.append("audit_task")
        totals.update(flags)
        projects.append(dict(**project, flags=flags, by_model=details))
    return dict(schema="codingtrials.calibration/1", protocol_id=data["protocol_id"],
                domain=data["domain"], repeats=repeats, models=models,
                projects=len(projects), totals=dict(totals), results=projects,
                caution="Model IDs do not establish independent families. Review budgets, "
                        "runtime and task validity before changing the suite.")


def export(folders, out):
    if out:
        need(out.suffix.lower() == ".json", "Choose a new .json file for --out")
    result = summarize(dashboard.verified_data(folders, out))
    if out is None:
        ops.emit(result)
    else:
        with dashboard.create(out) as f:
            json.dump(result, f, allow_nan=False, indent=2)
            f.write("\n")
        ops.emit(dict(output=str(out), projects=result["projects"], totals=result["totals"]))
