"""Descriptive within-model budget comparisons, separate from scored comparisons."""

from collections import Counter
import json

from tools.operations import emit, need
from . import dashboard, report


def summarize(folders):
    need(len(folders) >= 2, "Supply at least two different budget runs")
    baseline = None
    results = {}
    for folder in folders:
        m, rows, stats = report.load(folder)
        p = m["protocol"]
        need(p.get("study") == "token-budget", "Expected an unranked token-budget study")
        cap = p["max_tokens"]
        need(cap not in results, "Duplicate token budget")
        common = {k: v for k, v in p.items() if k != "max_tokens"}
        identity = [common, m["model"], m["quantization"], m["runtime"], m["hardware"]]
        if baseline is None:
            baseline = identity
        need(identity == baseline, "Only the token budget may vary. Check scope, runtime and hardware.")
        calls = [c for r in rows for c in r["requests"].values()]
        results[cap] = dict(
            protocol_id=m["protocol_id"], max_tokens=cap,
            direct=stats["direct"]["status_counts"], assisted=stats["assisted"]["status_counts"],
            attempts=len(rows), requests=len(calls), repairs=stats["repairs"], fixes=stats["fixes"],
            request_s=stats["assisted"]["generation_s"], completion_tokens=stats["completion_tokens"],
            truncations=sum(c["failure"] == "truncated" for c in calls),
            timeouts=sum(c["failure"] == "generation_timeout" for c in calls),
            repair_development=dict(Counter(r["development"]["repair"]["status"] for r in rows
                                            if "repair" in r["requests"])),
            projects={task["id"]: {stage: sum(r[stage]["solved"] for r in rows if r["id"] == task["id"])
                                   for stage in report.STAGES} for task in p["tasks"]})
    return dict(schema="codingtrials.budget/1", ranked=False, model=m["model"],
                quantization=m["quantization"], pack=p["pack"], domain=p["domain"],
                timeout_s=p["timeout_s"], repeats=p["repeats"],
                runs=[results[k] for k in sorted(results)])


def export(folders, out):
    if out:
        need(out.suffix.lower() == ".json" and
             all(not out.resolve().is_relative_to(f.resolve()) for f in folders),
             "Choose a new JSON file outside the input runs")
    result = summarize(folders)
    if out:
        with dashboard.create(out) as dest:
            json.dump(result, dest, indent=2, allow_nan=False)
            dest.write("\n")
    emit(result)
