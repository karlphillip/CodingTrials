"""Only complete, scope-verified schedules can produce preview results."""

import csv
import zipfile
from collections import Counter
from statistics import mean

from bench import score
from engineering import reporting
from tools.operations import need

from .core import results as evidence
from .core.catalog import CORE, TOTAL
from . import dashboard, protocol, scope, seeds, telemetry

STAGES = ("direct", "assisted")


def checked_rows(folder, manifest, *, complete=True, reading=False):
    items = protocol.validate(manifest, reading=reading)
    order = manifest["protocol"]["schedule"]
    rows = evidence.rows_from(folder)
    expected = order if complete else order[:len(rows)]
    need([[r["id"], r["trial"]] for r in rows] == expected, "Missing, duplicate or wrong trial")
    evidence.evidence(folder, manifest, rows, items)
    for r in rows:
        for stage, call in r["requests"].items():
            seeds.verify(manifest["protocol"], r["id"], r["trial"], stage, call)
        for stage in STAGES:
            g = r[stage]
            need(g["total"] == TOTAL and g["solved"] == (g["status"] == "pass")
                 and g["solved"] == (g["passed"] == TOTAL), "Inconsistent trial")
    return rows


def group(values):
    return dict(projects=len(values), solved=sum(x["solved"] for x in values),
                attempts=sum(x["attempts"] for x in values),
                reliable_projects=sum(x["always_solved"] for x in values),
                score=score.percent(mean(x["rate"] for x in values)))


def stage_stats(m, rows, stage):
    tasks = score.by_task(m, rows, stage)
    by_domain = {}
    for task in tasks.values():
        by_domain.setdefault(task["domain"], []).append(task)
    domains = {name: group(values) for name, values in by_domain.items()}
    # Average before rounding. Never fill unselected domains with zeros.
    out = group(list(tasks.values()))
    out["score"] = score.percent(mean(mean(v["rate"] for v in group_tasks)
                                      for group_tasks in by_domain.values()))
    out.update(domains=domains, status_counts=dict(Counter(r[stage]["status"] for r in rows)),
               generation_s=round(sum(r[stage]["generation_s"] for r in rows), 4),
               core_solved=sum(not any(i < CORE for i in r[stage]["failed_cases"]) for r in rows))
    return out


def summary(m, rows, sessions):
    need(sessions and list(sessions.values())[-1]["state"] == "finished", "Unfinished sessions")
    for row in rows:
        clock = row["clock"]
        need(clock["end_s"] <= sessions[clock["session"]]["active_s"] + 0.002, "Bad session time")
    p = m["protocol"]
    calls = [req for row in rows for req in row["requests"].values()]
    measured = sum(s["active_s"] for s in sessions.values())
    elapsed = sum(r["clock"]["end_s"] - r["clock"]["start_s"] for r in rows)
    need(elapsed <= measured + 0.01, "Trial time exceeds measured active time")
    if len(sessions) == 1 and not next(iter(sessions.values()))["resumed"]:
        need(sum(c["generation_s"] for c in calls) <= elapsed + 0.01, "Timing mismatch")
    stats = {s: stage_stats(m, rows, s) for s in STAGES}
    stats.update(domain=p["domain"], smoke=p["smoke"], pack=p["pack"], requests=len(calls),
                 repairs=len(calls) - len(rows), accepted=sum(r["selected"] == "repair" for r in rows),
                 fixes=sum(r["assisted"]["solved"] and not r["direct"]["solved"] for r in rows),
                 sessions=len(sessions), active_s=round(measured, 4),
                 peak_mib=max((v[1] for s in sessions.values() for v in s["gpu"]["samples"]), default=None))
    if p.get("telemetry"):
        stats["device"] = telemetry.summary(sessions)
    for k in ("prompt_tokens", "completion_tokens"):
        stats[k] = sum(req[k] for req in calls) if all(type(req.get(k)) is int for req in calls) else None
    return stats


def title(m, stats):
    profile = next((name for name, module in scope.CHALLENGES.items()
                    if stats["pack"] == module.PACK), "preview")
    domain = scope.title(stats["domain"], profile)
    name = {"challenge": "Challenge", "challenge-2": "Challenge 2", "challenge-3": "Challenge 3"}.get(profile, "preview")
    if stats["pack"] == "complete":
        name = "Complete"
    if "difficulty" in m["protocol"]:
        domain += " · " + m["protocol"]["difficulty"].title()
    mode = " · unranked smoke" if stats["smoke"] else ""
    if m["protocol"]["repeats"] == 5:
        mode = " · confirmation"
    if "study" in m["protocol"]:
        mode = f" · unranked budget study · {m['protocol']['max_tokens']} tokens"
    return f"CodingTrials v4 {name} · {domain}{mode} · {m['label']}"


def breakdown(stats):
    def fmt(x):
        return f"{x['score']:.2f}% ({x['solved']}/{x['attempts']})"

    first, final = stats["direct"], stats["assisted"]
    for name in final["domains"]:
        a, b = first["domains"][name], final["domains"][name]
        yield name, fmt(a), fmt(b), f"{b['reliable_projects']}/{b['projects']}"
    if stats["domain"] == "all":
        yield "Overall", fmt(first), fmt(final), f"{final['reliable_projects']}/{final['projects']}"


HEADERS = ("Domain", "First attempt", "After policy", "All repeats after policy")


def lines(m, stats):
    result = ["# " + title(m, stats), "", f"{stats['pack']} · protocol {m['protocol_id']}", "",
              "| " + " | ".join(HEADERS) + " |", "|---|---:|---:|---:|"]
    result.extend("| " + " | ".join(row) + " |" for row in breakdown(stats))
    result.extend(["", f"{stats['requests']} requests, {stats['repairs']} repairs, "
                   f"{stats['accepted']} accepted, {stats['fixes']} strict fixes.",
                   f"{stats['assisted']['generation_s']} s in model requests over {stats['sessions']} sessions."])
    for label, stage in (("First attempt", stats["direct"]), ("After policy", stats["assisted"])):
        counts = stage["status_counts"]
        budget = counts.get("generation_timeout", 0) + counts.get("truncated", 0)
        wrong = counts.get("wrong_answer", 0)
        extra = ", ".join(f"{name.replace('_', ' ')} × {n}" for name, n in sorted(counts.items())
                          if name not in ("pass", "wrong_answer", "truncated", "generation_timeout"))
        result.append(f"{label} · {budget} generation budget misses, {wrong} wrong answers, "
                      f"{extra or 'no other failures'}.")
    return "\n".join(result) + "\n"


def artifacts(m, rows, sessions):
    names = evidence.artifacts(m, rows, sessions)
    if m["protocol"]["version"] in (protocol.VERSION, protocol.PREVIEW6, protocol.PREVIEW5, protocol.PREVIEW4, protocol.PRIOR_DASHBOARD, protocol.PRIOR_CHALLENGE):
        names.append("dashboard.json")
    return names


def stamp(folder, m, rows, sessions):
    return dict(version=m["protocol"]["version"],
                digest=evidence.digest(folder, artifacts(m, rows, sessions)))


def finish(folder, m):
    rows = checked_rows(folder, m)
    sessions = reporting.read_sessions(folder)
    stats = summary(m, rows, sessions)
    score.write_json(folder / "scores.json", stats)
    (folder / "report.md").write_text(lines(m, stats), encoding="utf-8")
    data = dashboard.sealed(folder, m, rows, stats)
    score.write_json(folder / "dashboard.json", data)
    (folder / "report.html").write_text(dashboard.render(data), encoding="utf-8")
    by_id = {d["id"]: d for d in m["protocol"]["tasks"]}
    with (folder / "trials.csv").open("w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(["scope", "domain", "task", "trial", "stage", "selection", "status",
                         "passed", "total", "request_seconds", "completion_tokens", "prompt_tokens"])
        for row in rows:
            for stage in STAGES:
                g = row[stage]
                writer.writerow([stats["domain"], by_id[row["id"]]["domain"], row["id"], row["trial"],
                                 stage, "direct" if stage == "direct" else row["selected"], g["status"],
                                 g["passed"], g["total"], g["generation_s"], g["completion_tokens"],
                                 g["prompt_tokens"]])
    score.write_json(folder / "complete.json", stamp(folder, m, rows, sessions))
    return stats


def load(folder):
    m = evidence.read(folder / "manifest.json")
    rows = checked_rows(folder, m, reading=True)
    sessions = reporting.read_sessions(folder)
    need(evidence.read(folder / "complete.json") == stamp(folder, m, rows, sessions),
         "Completed evidence changed")
    stats = summary(m, rows, sessions)
    need(evidence.read(folder / "scores.json") == stats, "Scores do not reproduce")
    if m["protocol"]["version"] in (protocol.VERSION, protocol.PREVIEW6, protocol.PREVIEW5, protocol.PREVIEW4, protocol.PRIOR_DASHBOARD, protocol.PRIOR_CHALLENGE):
        need(evidence.read(folder / "dashboard.json") == dashboard.sealed(folder, m, rows, stats),
             "Dashboard data does not reproduce")
    return m, rows, stats


def archive(folder, path):
    m, rows, _ = load(folder)
    names = artifacts(m, rows, reporting.read_sessions(folder))
    with zipfile.ZipFile(path, "x", zipfile.ZIP_DEFLATED) as z:
        for name in sorted(names + ["complete.json"]):
            z.write(folder / name, folder.name + "/" + name)


def compare(left, right):
    a, rows_a, first = load(left)
    b, rows_b, second = load(right)
    protocol.compatible(a, b)
    need(evidence.read(left / "complete.json") != evidence.read(right / "complete.json"),
         "Same run on both sides")
    data = dashboard.build([(a, rows_a, first), (b, rows_b, second)])
    out = dict(domain=first["domain"], protocol=a["protocol_id"], A=a["label"], B=b["label"],
               statistics=data["statistics"])
    for stage in STAGES:
        x, y = first[stage], second[stage]
        # The complete catalog has unequal project counts. Weight domains equally.
        def rate(group):
            return mean(v["solved"] / v["attempts"] for v in group["domains"].values())
        out[stage] = dict(A_score=x["score"], B_score=y["score"],
                          delta_B_minus_A_pp=score.percent(rate(y) - rate(x)))
    return out
