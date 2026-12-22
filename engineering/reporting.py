"""Integrity checks, domain-balanced scores and repair accounting."""

import csv
import json
import math
import zipfile
from collections import Counter
from pathlib import Path
from statistics import median

from bench import score
from bench.tasks import fingerprint

from . import evaluate, run, view
from .tasks import parse_submission


def need(ok, text):
    if not ok:
        raise ValueError(text)


def evidence(folder, m, rows):
    meta = {item["id"]: item for item in m["protocol"]["tasks"]}
    previous = {}
    for row in rows:
        need(
            fingerprint({k: v for k, v in row.items() if k != "row_digest"}) == row["row_digest"],
            "Trial changed",
        )
        k = row["id"]
        task = meta[k]
        tag = f"{k}-{row['trial']}"
        decision = run.read_record(folder / "decisions" / f"{tag}.json", fingerprint([m, tag]))
        need(
            fingerprint(decision) == row["decision_digest"] and decision == row["decision"],
            "Decision changed",
        )
        want_repair = (
            m["protocol"]["repair"] != "off" and row["development"]["direct"]["status"] != "pass"
        )
        need(
            set(row["requests"]) == ({"direct", "repair"} if want_repair else {"direct"}),
            "Wrong request budget",
        )
        selected = (
            "repair"
            if want_repair and row["development"]["repair"]["status"] == "pass"
            else "direct"
        )
        need(row["selected"] == decision["chosen"] == selected, "Invalid acceptance decision")
        need(
            row["assisted"]["source_digest"] == decision["source_digest"], "Selected source changed"
        )
        sources = {}
        for s in ["direct", "repair"] if want_repair else ["direct"]:
            file = f"answers/{tag}-{s}.json"
            messages = json.loads((folder / file).read_text())["messages"]
            identity = fingerprint([m, tag, s, messages])
            data = run.read_record(folder / file, identity)
            need(fingerprint(data) == decision["artifacts"][file], "Reply changed")
            need(
                len(messages) == (1 if s == "direct" else 3)
                and fingerprint(messages[0]["content"]) == task["prompt"],
                "Wrong initial prompt",
            )
            need(
                row["requests"][s] == {a: b for a, b in data["reply"].items() if a != "content"},
                "Request counters changed",
            )
            file = f"development/{tag}-{s}.json"
            dev = run.read_record(folder / file, fingerprint([identity, data["reply"]]))
            need(
                fingerprint(dev) == decision["artifacts"][file]
                and dev["result"] == row["development"][s],
                "Development record changed",
            )
            content = data["reply"]["content"]
            sources[s] = (
                parse_submission(task["editable"], content)
                if not data["reply"]["failure"]
                else None
            )
            if s == "direct":
                original = messages[0]
                prior = (
                    content if sources[s] else "[No complete, correctly formatted source returned.]"
                )
            else:
                need(
                    messages[0] == original
                    and messages[1] == dict(role="assistant", content=prior),
                    "Changed history during repair",
                )
                need(
                    messages[2]["content"]
                    == evaluate.feedback(task["editable"], row["development"]["direct"]),
                    "Wrong diagnostic",
                )
        for s, choice in [("direct", "direct"), ("assisted", selected)]:
            g = row[s]
            need(
                g["source_digest"] == fingerprint(sources[choice]),
                "Code differs from the submitted reply",
            )
            expected = row["development"][choice]["failed"] + g["hidden"]["failed"]
            for counter in ("completion_tokens", "prompt_tokens", "generation_s"):
                costs = [
                    row["requests"][k].get(counter)
                    for k in (["direct"] if s == "direct" else row["requests"])
                ]
                need(
                    g[counter] == (None if None in costs else sum(costs)),
                    "Incorrect request accounting",
                )
            need(
                g["failed_cases"] == expected
                and g["passed"] == task["count"] - len(expected)
                and all(0 <= i < task["count"] for i in expected)
                and expected == sorted(set(expected)),
                "Bad case counts",
            )
        clock = row["clock"]
        name = clock["session"]
        need(
            clock["end_s"] >= clock["start_s"] >= previous.get(name, 0)
            and 0 <= clock["fresh_generation_s"] <= clock["end_s"] - clock["start_s"] + 0.002,
            "Inconsistent monotonic durations",
        )
        previous[name] = clock["end_s"]


def read_sessions(folder):
    return {f.stem: json.loads(f.read_text()) for f in sorted((folder / "sessions").glob("*.json"))}


def metrics(m, rows, stage):
    stats = score.summary(m, rows, stage)
    times = [r[stage]["generation_s"] for r in rows]
    stats.update(
        generation_total_s=round(sum(times), 4),
        generation_median_s=round(median(times), 4),
        generation_p95_s=round(sorted(times)[math.ceil(0.95 * len(times)) - 1], 4),
    )
    for key in ("prompt_tokens", "completion_tokens"):
        counts = [r[stage][key] for r in rows]
        stats[key] = sum(counts) if all(type(c) == int for c in counts) else None
    if m["protocol"]["temperature"] == 0:
        stats["pass_at_3"] = None
    groups = Counter()
    for r in rows:
        t = stats["per_task"][r["id"]]
        hidden = set(range(t["dev"], t["count"]))
        fail = hidden.intersection(t["baseline_failed"])
        broken = set(r[stage]["failed_cases"])
        chosen = "direct" if stage == "direct" else r["selected"]
        for part in [r["development"][chosen], r[stage]["hidden"]]:
            builds = part["builds"]
            if "checked" in builds:
                groups["cpp_checked_batches"] += 1
                if builds["checked"]["status"] != "pass":
                    groups["cpp_failed_checked_batches"] += 1
                    if builds["release"]["status"] == "pass":
                        groups["cpp_release_pass_checked_fail"] += 1
        groups["hidden_total"] += len(hidden)
        groups["hidden_passed"] += len(hidden - broken)
        if m["protocol"]["track"] == "projects":
            for key, ids in [("fail_to_pass", fail), ("pass_to_pass", hidden - fail)]:
                groups[key + "_total"] += len(ids)
                groups[key + "_passed"] += len(ids - broken)
                t[key + "_total"] = t.get(key + "_total", 0) + len(ids)
                t[key + "_passed"] = t.get(key + "_passed", 0) + len(ids - broken)
    stats["diagnostics"] = dict(groups)
    return stats


def summary(m, rows, sessions):
    score.validate(m, rows)
    need([(r["id"], r["trial"]) for r in rows] == run.schedule(m), "Wrong schedule")
    out = {stage: metrics(m, rows, stage) for stage in m["protocol"]["stages"]}
    calls = [x for r in rows for x in r["requests"].values()]

    def total(field):
        return sum(x[field] for x in calls) if all(field in x for x in calls) else None

    attempts = sum("repair" in r["requests"] for r in rows)
    saved = sum(r["selected"] == "repair" for r in rows)
    out["policy"] = dict(
        total_calls=len(calls),
        attempted=attempts,
        accepted=saved,
        rejected=attempts - saved,
        failed_initial_development=sum(
            r["development"]["direct"]["status"] != "pass" for r in rows
        ),
        hidden_misses_after_dev_pass=sum(
            r["development"]["direct"]["status"] == "pass" and not r["direct"]["solved"]
            for r in rows
        ),
        fixed=sum(not r["direct"]["solved"] and r["assisted"]["solved"] for r in rows),
        regressed=sum(r["direct"]["solved"] and not r["assisted"]["solved"] for r in rows),
        completion_tokens=total("completion_tokens"),
        prompt_tokens=total("prompt_tokens"),
        repair_generation_s=round(
            sum(r["requests"]["repair"]["generation_s"] for r in rows if "repair" in r["requests"]),
            4,
        ),
    )
    measured = sum(s["active_s"] for s in sessions.values())
    rows_elapsed = sum(r["clock"]["end_s"] - r["clock"]["start_s"] for r in rows)
    for r in rows:
        clock = r["clock"]
        need(
            clock["end_s"] <= sessions[clock["session"]]["active_s"] + 0.002,
            "Clock extends past session",
        )
    need(rows_elapsed <= measured + 0.01, "Trial time exceeds measured active time")
    clean = (
        len(sessions) == 1
        and list(sessions.values())[0]["state"] == "finished"
        and not list(sessions.values())[0]["resumed"]
    )
    if clean:
        need(sum(c["generation_s"] for c in calls) <= rows_elapsed + 0.01, "Timing mismatch")
    out["timing"] = dict(
        sessions=len(sessions),
        uninterrupted=clean,
        measured_active_s=round(measured, 4),
        recorded_trial_s=round(rows_elapsed, 4),
        summed_request_s=out["assisted"]["generation_total_s"],
        note="Monotonic session and trial times."
        if clean
        else "Interrupted. Active time excludes offline gaps and may omit work lost before a checkpoint.",
    )
    return out


def lines(m, stats):
    p = m["protocol"]
    result = [f"# {m['label']} / {p['track']}", "", f"Protocol `{m['protocol_id']}`", ""]
    if p["smoke"]:
        result += ["**Smoke only. Excluded from model comparisons.**", ""]
    result += ["| Domain | First attempt | After policy |", "|---|---:|---:|"]
    a, b = stats["direct"], stats["assisted"]

    def fmt(x):
        return f"{x['score']:.2f} ({x['solved']}/{x['attempts']})"

    for name in a["domains"]:
        result.append(f"| {name} | {fmt(a['domains'][name])} | {fmt(b['domains'][name])} |")
    result += [f"| **Overall** | **{fmt(a)}** | **{fmt(b)}** |", ""]
    counter = stats["policy"]
    result += [
        f"{counter['total_calls']} requests. {counter['attempted']} repairs attempted, "
        f"{counter['accepted']} accepted on development checks, {counter['fixed']} strict fixes, "
        f"{counter['regressed']} regressions. {counter['hidden_misses_after_dev_pass']} initial answers "
        "passed development and failed held-out tests.",
        "",
    ]
    if p["track"] == "projects":
        for name, stats_once in [("First attempt", a), ("After policy", b)]:
            d = stats_once["diagnostics"]
            result += [
                f"{name} resolved {d['fail_to_pass_passed']}/{d['fail_to_pass_total']} previously failing "
                f"held-out cases and retained {d['pass_to_pass_passed']}/{d['pass_to_pass_total']} "
                "previously passing cases.",
                "",
            ]
    timing = stats["timing"]
    result += [
        f"{timing['summed_request_s']} s in model requests. {timing['measured_active_s']} s of measured "
        f"active time. {timing['note']}",
        "",
        f"Prompt tokens {counter['prompt_tokens']}. "
        f"Completion tokens {counter['completion_tokens']}. Missing usage counts are unknown.",
        "",
        "One vote per task, equal domain weights. Each task requires every case and required build. "
        "Scores are specific to this workload.",
    ]
    return "\n".join(result) + "\n"


def finish(folder, m, rows):
    evidence(folder, m, rows)
    sessions = read_sessions(folder)
    stats = summary(m, rows, sessions)
    score.write_json(folder / "scores.json", stats)
    (folder / "report.md").write_text(lines(m, stats), encoding="utf8")
    (folder / "report.html").write_text(view.render([(m, rows, stats)]), encoding="utf8")
    with (folder / "trials.csv").open("w", newline="", encoding="utf8") as file:
        w = csv.writer(file)
        w.writerow(
            [
                "task",
                "trial",
                "stage",
                "status",
                "passed",
                "total",
                "development_passed",
                "selected",
                "seconds_including_prior",
                "completion_tokens_including_prior",
                "prompt_tokens_including_prior",
            ]
        )
        for r in rows:
            for s in m["protocol"]["stages"]:
                g = r[s]
                w.writerow(
                    [
                        r["id"],
                        r["trial"],
                        s,
                        g["status"],
                        g["passed"],
                        g["total"],
                        g["public_passed"],
                        r["selected"] if s == "assisted" else "direct",
                        g["generation_s"],
                        g["completion_tokens"],
                        g["prompt_tokens"],
                    ]
                )
    patches = {p.name: fingerprint(p.read_text()) for p in (folder / "patches").glob("*.diff")}
    receipt = dict(digest=fingerprint([m, rows, sessions, stats, patches, rendered(folder)]))
    score.write_json(folder / "complete.json", receipt)
    return stats


def rendered(folder):
    return [
        fingerprint((folder / f).read_text(encoding="utf-8"))
        for f in ("trials.csv", "report.md", "report.html")
    ]


def load(folder):
    folder = Path(folder)
    m = json.loads((folder / "manifest.json").read_text())
    need(m["protocol"]["version"] == evaluate.VERSION, "Different suite version")
    rows = [json.loads(line) for line in (folder / "results.jsonl").read_text().splitlines()]
    receipt = json.loads((folder / "complete.json").read_text())
    sessions = read_sessions(folder)
    patches = {p.name: fingerprint(p.read_text()) for p in (folder / "patches").glob("*.diff")}
    stats = json.loads((folder / "scores.json").read_text())
    need(
        receipt["digest"] == fingerprint([m, rows, sessions, stats, patches, rendered(folder)]),
        "Completed artifacts changed",
    )
    evidence(folder, m, rows)
    need(summary(m, rows, sessions) == stats, "Scores do not reproduce")
    return m, rows, stats


def compare(left, right, html=None):
    a = load(left)
    b = load(right)
    need(
        not a[0]["protocol"]["smoke"] and not b[0]["protocol"]["smoke"],
        "Smoke runs cannot be compared",
    )
    need(
        a[0]["protocol_id"] == b[0]["protocol_id"],
        "Different tracks, workers, budgets, or protocol settings",
    )
    result = {}
    for stage in ("direct", "assisted"):
        paired = score.paired(a[:2], b[:2], stage)
        for label, run_data in zip(["A", "B"], [a, b]):
            paired[label + "_generation_s"] = run_data[2][stage]["generation_total_s"]
            paired[label + "_uninterrupted"] = run_data[2]["timing"]["uninterrupted"]
        result[stage] = paired
    if html:
        with html.open("x", encoding="utf8") as file:
            file.write(view.render([a, b], result))
    return result


def archive(folder, out):
    m, rows, _ = load(folder)
    paths = [
        "manifest.json",
        "complete.json",
        "scores.json",
        "results.jsonl",
        "trials.csv",
        "report.md",
        "report.html",
    ]
    paths.extend(str(p.relative_to(folder)) for p in (folder / "sessions").glob("*.json"))
    for r in rows:
        tag = f"{r['id']}-{r['trial']}"
        paths.append(f"decisions/{tag}.json")
        for stage in r["requests"]:
            paths.extend([f"answers/{tag}-{stage}.json", f"development/{tag}-{stage}.json"])
        if m["protocol"]["track"] == "projects":
            paths.append(f"patches/{tag}.diff")
    with zipfile.ZipFile(out, "x", zipfile.ZIP_DEFLATED) as z:
        for name in sorted(set(paths)):
            path = folder / name
            need(path.resolve().is_relative_to(folder.resolve()), "File escaped report directory")
            z.write(path, folder.name + "/" + name)
