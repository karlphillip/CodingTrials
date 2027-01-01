"""Reproduce the two-round scores and timings offline from private checkpoints."""
from collections import Counter
from datetime import datetime
from itertools import combinations
import json
import zipfile

from bench.score import write_json
from bench.tasks import fingerprint
from engineering import reporting
from tools.operations import need
from tools.report_parts import pack_title
from tools import report as csv_report, scorecard

from .. import catalog, pilot, telemetry, comparison as paired
from ..core import results as evidence
from . import protocol, records
from .totals import counts


def summary(folder, m):
    protocol.validate(m)
    items = records.checkpoints(folder, m, complete=True)
    rows = [records.public(t) for t in items]
    need(fingerprint(rows) == fingerprint(evidence.rows_from(folder)), "Results differ from evidence")
    sessions = reporting.read_sessions(folder)
    need(sessions and list(sessions) == [f"{i+1:03}" for i in range(len(sessions))],
         "Missing sessions")
    last = sessions[max(sessions)]
    need(last["state"] == "finished" and last["rows"] == len(rows), "Run unfinished")
    wall = (datetime.fromisoformat(last["at_utc"]) -
            datetime.fromisoformat(sessions["001"]["started_utc"])).total_seconds()
    need(wall >= 0 and all(c["session"] in sessions for t in items for c in t["attempts"]),
         "Inconsistent session history")
    p = m["protocol"]
    domains = {t["id"]: t["domain"] for t in p["tasks"]}
    groups = {name: counts([r for r in rows if domains[r["id"]] == name])
              for name in sorted(set(domains.values()))}
    calls = [c for r in rows for c in r["requests"].values()]
    reported = [c for c in calls if "seed" in c.get("provider", {})]
    drafts = [c["draft"] for c in calls if c.get("draft")]
    gpu = telemetry.summary(sessions)
    gpu["peak_used_mib"] = max((x[1] for s in sessions.values() for x in s["gpu"]["samples"]), default=None)
    stats = dict(label=m["label"], model=m["model"], card=m["card"], protocol=m["protocol_id"],
                 ranked=p["ranked"], smoke=p["smoke"], domains=groups, overall=counts(rows),
                 sessions=len(sessions), elapsed_s=wall, active_s=sum(s["active_s"] for s in sessions.values()),
                 requests=len(calls), generation_s=sum(c["generation_s"] for c in calls),
                 completion_tokens=(sum(c["completion_tokens"] for c in calls)
                                    if all("completion_tokens" in c for c in calls) else None),
                 seed_unreported=len(calls)-len(reported),
                 seed_mismatch=sum(c["seed"] != c["provider"]["seed"] for c in reported),
                 draft=dict(coverage=len(drafts), **{k: sum(d[k] for d in drafts) for k in ("offered","accepted")}),
                 interrupted=len(sessions) > 1, telemetry=gpu, expand_next=[k for k,g in groups.items()
                                           if p["ranked"] and g["final"] == g["projects"]])
    if p["pack"] == pilot.PACK or p["pack"] in catalog.COLLECTION:
        stats["pack"] = p["pack"]
    if p["pack"] in catalog.COLLECTION:
        stats["hidden_rejections"] = sum(
            "hidden" in attempt and attempt["status"] != "pass"
            for item in items for attempt in item["attempts"]
        )
    if p["pack"] in ("challenge-7", "challenge-8-pilot", *catalog.COMPOSITIONS, *catalog.STRESS_PILOTS):
        stats["attempt_outcomes"] = {
            label: dict(Counter(item["attempts"][index]["status"] for item in items))
            for label, index in (("round1", 0), ("last_attempt", -1))
        }
    # Preserve the exact score schema of sealed runs that predate session revisions.
    if any("revision" in s for s in sessions.values()):
        stats.update(framework_version=p["version"], revisions=[s.get("revision") for s in sessions.values()])
    return rows, stats


def lines(stats):
    c = stats["overall"]
    prefix = "Challenge 5 pilot · " if stats.get("pack") == pilot.PACK else ""
    detail = ""
    if stats.get("pack") in catalog.COLLECTION:
        prefix = pack_title(stats) + " · "
        cost = f'{stats["active_s"]/c["final"]:.2f} s' if c["final"] else "n/a"
        detail = (f'Primary score is Round 1 · active time per final solve {cost} · '
                  f'development passes rejected by hidden checks {stats["hidden_rejections"]}\n')
    if stats.get("pack") in ("challenge-7", "challenge-8-pilot", *catalog.COMPOSITIONS, *catalog.STRESS_PILOTS):
        for key, label in (("round1", "Round 1"), ("last_attempt", "Last attempt")):
            outcomes = sorted(stats["attempt_outcomes"][key].items())
            detail += label + " outcomes · " + " · ".join(f"{k} {n}" for k, n in outcomes) + "\n"
    if ((stats.get("pack") in (*catalog.PIPELINES, "challenge-7", *catalog.COMPOSITIONS) and stats["ranked"])
            or (stats.get("pack") in ("challenge-8-pilot", *catalog.STRESS_PILOTS)
                and c["projects"] == catalog.PILOT_SIZES[stats["pack"]])):
        for key, label in (("round1", "Round 1"), ("final", "Final")):
            full = [d for d, g in stats["domains"].items() if g[key] == g["projects"]]
            detail += f"{label} perfect domains · {', '.join(full) or 'none'}\n"
    return (f"{prefix}{scorecard.build_label(stats)}\n"
            f"{stats['label']} · {'ranked' if stats['ranked'] else 'unranked'}\n"
            f"Round 1 {c['round1']}/{c['projects']} · recovered {c['recovered']}/{c['eligible']} "
            f"· final {c['final']}/{c['projects']}\n"
            f"{detail}Elapsed {stats['elapsed_s']:.2f} s · active {stats['active_s']:.2f} s · "
            f"model {stats['generation_s']:.2f} s · {stats['requests']} requests\n"
            f"Seeds unreported {stats['seed_unreported']} · mismatches {stats['seed_mismatch']}")


def dataset(rows, stats):
    return dict(stats, trials=rows)


def names(folder, m):
    return ["manifest.json", "results.jsonl", "scores.json", "trials.csv", "report.html",
            "dashboard.json", "report.md",
            *("answers/"+k+".json" for k, _ in m["protocol"]["schedule"]),
            *("sessions/"+k+".json" for k in reporting.read_sessions(folder))]


def stamp(folder, m):
    return dict(version=protocol.VERSION, digest=evidence.digest(folder, names(folder, m)))


def finish(folder, m):
    need(evidence.read(folder/"manifest.json") == m, "Manifest changed")
    rows, stats = summary(folder, m)
    data = {"runs": [dataset(rows, stats)]}
    write_json(folder/"scores.json", stats)
    write_json(folder/"dashboard.json", data)
    (folder/"report.html").write_text(scorecard.render(data), encoding="utf-8")
    (folder/"report.md").write_text(lines(stats)+"\n", encoding="utf-8")
    domains = {t["id"]: t["domain"] for t in m["protocol"]["tasks"]}
    csv_report.write_trials(folder/"trials.csv", rows, stats, domains)
    write_json(folder/"complete.json", stamp(folder, m))
    return stats


def load(folder):
    m = evidence.read(folder/"manifest.json")
    need(m["protocol"]["version"] == protocol.VERSION, "Choose only two-round runs")
    rows, stats = summary(folder, m)
    need(evidence.read(folder/"complete.json") == stamp(folder, m), "Completed evidence changed")
    need(evidence.read(folder/"scores.json") == stats and
         evidence.read(folder/"dashboard.json") == {"runs":[dataset(rows, stats)]},
         "Scores or dashboard do not reproduce")
    # A legacy manifest records the original version, but no Git revision.
    stats.setdefault("framework_version", m["protocol"]["version"])
    return m, rows, stats


def archive(folder, path):
    m, _, _ = load(folder)
    need(not path.resolve().is_relative_to(folder.resolve()), "Archive outside the evidence folder")
    with zipfile.ZipFile(path, "x", zipfile.ZIP_DEFLATED) as z:
        for name in names(folder, m)+["complete.json"]:
            z.write(folder/name, folder.name+"/"+name)


def comparison(folders):
    need(1 <= len(folders) <= 26 and len({f.resolve() for f in folders}) == len(folders),
         "Select 1 to 26 different runs")
    runs = []
    reference = None
    for path in folders:
        m, rows, stats = load(path)
        if reference is None:
            reference = m
        else:
            protocol.match(m, reference)
        runs.append(dataset(rows, stats))
    data = dict(runs=runs)
    if len(runs) > 1:
        data.update(repeats=1, domains=sorted(runs[0]["domains"]),
                    projects=[dict(id=t["id"], domain=t["domain"]) for t in reference["protocol"]["tasks"]])
        if runs[0]["ranked"]:
            data["paired"] = paired.analyze(data)
        data["effort_pairs"] = [[i,j] for i,j in combinations(range(len(runs)),2)
                                if protocol.effort_pair(runs[i], runs[j])]
    return data


def fresh(out, folders):
    need(out.suffix == ".html" and all(not p.exists() and not p.is_symlink() and
         not any(p.resolve().is_relative_to(f.resolve()) for f in folders)
         for p in (out, out.with_suffix(".json"))), "Choose a fresh .html outside evidence folders")


def export(folders, out):
    fresh(out, folders)
    data = comparison(folders)
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.with_suffix(".json").open("x", encoding="utf-8") as f:
        json.dump(data, f, indent=2, allow_nan=False)
    with out.open("x", encoding="utf-8") as f:
        f.write(scorecard.render(data))
