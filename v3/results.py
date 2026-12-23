"""Reproduce strict scores, reliability, stress failures and cost from v3 evidence."""

import csv
import json
import zipfile
from html import escape
from statistics import mean

from bench import score
from bench.tasks import fingerprint
from engineering import reporting, run, view
from tools.operations import need

from . import protocol
from .catalog import CORE, LEVELS, TOTAL

STAGES = ("direct", "assisted")


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def rows_from(folder):
    return [json.loads(line) for line in (folder/"results.jsonl").read_text().splitlines()]


def evidence(folder, m, rows, projects):
    reporting.evidence(folder, m, rows)
    by_id = {t.id:t for t in projects}
    for r in rows:
        t = by_id[r["id"]]
        tag = f"{t.id}-{r['trial']}"
        reply = read(folder/"answers"/f"{tag}-{r['selected']}.json")["reply"]
        files = None if reply["failure"] else t.parse(reply["content"])
        need((folder/"patches"/(tag+".diff")).read_text() == t.change(files), "Changed patch")
        for stage, request in r["requests"].items():
            need(request.get("served_model") in (None, "", m["model"]), "Wrong model")
            check_batch(t, r["development"][stage], range(t.dev))
        for stage in STAGES:
            grade = r[stage]
            check_batch(t, grade["hidden"], range(t.dev, TOTAL))
            dev = r["development"]["direct" if stage=="direct" else r["selected"]]
            need(grade["public_passed"] == t.dev-len(dev["failed"]), "Incorrect development score")
            need(grade["status"] == (dev["status"] if dev["failed"] else grade["hidden"]["status"]),
                 "Inconsistent status")
            need(set(r["numeric"][stage]) == set(grade["hidden"]["builds"]), "Missing diagnostics")
        if r["selected"] == "direct":
            need(r["assisted"]["hidden"] == r["direct"]["hidden"] and
                 r["numeric"]["assisted"] == r["numeric"]["direct"], "Changed carried grade")


def check_batch(t, batch, indices):
    failures = batch["failed"]
    if not batch["builds"]:
        need(batch["status"] in ("generation_timeout", "format_error", "truncated")
             and failures == list(indices), "Missing build evidence")
        return
    need(set(batch["builds"]) == set(t.modes), "Wrong build modes")
    union = set()
    status = "pass"
    for mode in t.modes:
        b = batch["builds"][mode]
        need(b["failed"] == sorted(set(b["failed"])) and set(b["failed"]) <= set(indices)
             and (b["status"] == "pass") == (not b["failed"]), "Inconsistent build")
        if b["status"] != "pass" and status in ("pass", "wrong_answer"):
            status = b["status"]
        union.update(b["failed"])
    need(failures == sorted(union) and batch["status"] == status, "Wrong build aggregation")


def summary(m, rows, sessions):
    need(sessions and list(sessions.values())[-1]["state"] == "finished", "Unfinished sessions")
    stats = reporting.summary(m, rows, sessions)
    samples = [v for s in sessions.values() for v in s["gpu"]["samples"]]
    stats["memory"] = dict(samples=len(samples), peak_used_mib=max((s[1] for s in samples), default=None),
                           total_mib=sorted({s[2] for s in samples}),
                           unavailable=[s["gpu"]["reason"] for s in sessions.values() if s["gpu"]["reason"]])
    for stage in STAGES:
        s = stats[stage]
        groups = {}
        for label in LEVELS.values():
            tasks = [d for d in s["per_task"].values() if d["difficulty"] == label]
            if tasks:
                groups[label] = score.percent(mean(d["rate"] for d in tasks))
        s["difficulty"] = groups
        core = [r for r in rows if not any(k < CORE for k in r[stage]["failed_cases"])]
        strict = [r for r in core if r[stage]["solved"]]
        s["robustness"] = dict(core_solved=len(core), retained=len(strict),
            retained_pct=score.percent(len(strict)/len(core)) if core else None,
            stress_misses=sorted({r["id"] for r in core if not r[stage]["solved"]}),
            stress_passed=sum(TOTAL-CORE-sum(i>=CORE for i in r[stage]["failed_cases"]) for r in rows),
            stress_total=(TOTAL-CORE)*len(rows))
        s["reliable_projects"] = sum(d["always_solved"] for d in s["per_task"].values())
        s["identical_sources"] = sum(len({r[stage]["source_digest"] for r in rows if r["id"] == k}) == 1
                                     for k in s["per_task"])
        tok, elapsed = s["completion_tokens"], s["generation_total_s"]
        s["completion_tokens_per_request_second"] = round(tok/elapsed,3) if elapsed and tok is not None else None
        s["development_pass_hidden_fail"] = sum(
            r[stage]["public_passed"] == s["per_task"][r["id"]]["dev"] and not r[stage]["solved"]
            for r in rows)
    return stats


def lines(m, stats):
    brief = [reporting.lines(m, stats).replace("# ", "# CodingTrials v3 · ", 1)]
    for stage in STAGES:
        s = stats[stage]
        robust = s["robustness"]
        brief.append(f"**{stage.title()}** · {s['reliable_projects']}/{s['tasks']} passed every trial. "
                     f"{robust['retained']}/{robust['core_solved']} core solves survived stress cases. "
                     f"{s['development_pass_hidden_fail']} development passes failed withheld cases. "
                     f"Median {s['generation_median_s']} s, p95 {s['generation_p95_s']} s. "
                     f"Completion tokens per request second {s['completion_tokens_per_request_second']}.")
    peak = stats["memory"]["peak_used_mib"]
    brief.append(f"Peak sampled device memory {peak} MiB." if peak is not None else
                 "Device memory unavailable or disabled.")
    return "\n\n".join(brief) + "\n"


def render(runs, pair=None):
    base = view.render(runs, pair).replace("LOCAL ENGINEERING BENCHMARK &nbsp; / &nbsp; 2.0",
                                          "CODINGTRIALS &nbsp; / &nbsp; 3.0", 1)
    base = base.replace("<title>Local Engineering Benchmark</title>", "<title>CodingTrials v3</title>", 1)
    extra = ["<section><h2>Reliability and stress tests</h2>",
             "<p>Official scores require all 28 cases. Core covers the first 18. Retained shows "
             "which core solves also passed the 10 stress cases. Repetitions share the same inputs.</p>",
             "<table><tr><th>Run · stage</th><th>Core</th><th>Retained</th><th>All trials</th>"
             "<th>Development pass, hidden miss</th><th>Median</th><th>P95</th><th>Tokens/s</th></tr>"]
    for name, (_, _, stats) in zip("AB", runs):
        for stage in STAGES:
            s = stats[stage]
            r = s["robustness"]
            rate = s["completion_tokens_per_request_second"]
            extra.append(f"<tr><td>{name} · {stage}</td><td>{r['core_solved']}/{s['attempts']}</td>"
                         f"<td>{r['retained']}/{r['core_solved']}</td>"
                         f"<td>{s['reliable_projects']}/{s['tasks']}</td>"
                         f"<td>{s['development_pass_hidden_fail']}</td>"
                         f"<td>{s['generation_median_s']:.2f} s</td><td>{s['generation_p95_s']:.2f} s</td>"
                         f"<td>{rate if rate is not None else 'Unknown'}</td></tr>")
    extra.append("</table><p class='sub'>Completion tokens per request second include prompt processing and "
                 "transport. Tokenizers may differ. Device memory includes other applications.</p>")
    for name, (_, _, stats) in zip("AB", runs):
        mem = stats["memory"]
        peak = mem["peak_used_mib"]
        text = f"{peak} MiB across {mem['samples']} samples" if peak is not None else "unavailable"
        extra.append(f"<p><b>{name}</b> · Peak observed device memory {text}</p>")
        for stage in STAGES:
            s = stats[stage]
            levels = " · ".join(f"{escape(k)} {v:.2f}%" for k,v in s["difficulty"].items())
            misses = ", ".join(s["robustness"]["stress_misses"]) or "none"
            extra.append(f"<p class='sub'>{stage.title()} · {levels} · Stress misses {escape(misses)}</p>")
    extra.append("</section>")
    return base.replace('<section class="results">', "".join(extra)+'<section class="results">', 1)


def artifacts(m, rows, sessions):
    names = ["manifest.json", "results.jsonl", "scores.json", "report.md", "report.html", "trials.csv"]
    names.extend("sessions/"+key+".json" for key in sessions)
    for r in rows:
        tag = f"{r['id']}-{r['trial']}"
        names += [f"decisions/{tag}.json",f"patches/{tag}.diff"]
        for stage in r["requests"]:
            names.extend(f"{d}/{tag}-{stage}.json" for d in ("answers", "development"))
    return names


def digest(folder, names):
    import hashlib
    out = {}
    for name in names:
        path = folder/name
        need(path.resolve().is_relative_to(folder.resolve()), "File escaped run")
        out[name] = hashlib.sha256(path.read_bytes()).hexdigest()
    return fingerprint(out)


def finish(folder, m, rows, projects):
    evidence(folder, m, rows, projects)
    sessions = reporting.read_sessions(folder)
    stats = summary(m, rows, sessions)
    score.write_json(folder/"scores.json", stats)
    (folder/"report.md").write_text(lines(m, stats), encoding="utf-8")
    (folder/"report.html").write_text(render([(m, rows, stats)]), encoding="utf-8")
    with (folder/"trials.csv").open("w", newline="", encoding="utf-8") as file:
        w = csv.writer(file)
        w.writerow(["task","trial","stage","selection","status","passed","total","stress_failed",
                    "request_seconds","completion_tokens","prompt_tokens","release_wrong_values",
                    "release_max_abs_error","release_shape_mismatches"])
        for r in rows:
            for stage in STAGES:
                g = r[stage]
                diag = r["numeric"][stage].get("release", {})
                w.writerow([r["id"],r["trial"],stage,"direct" if stage=="direct" else r["selected"],
                            g["status"],g["passed"],g["total"],sum(i>=CORE for i in g["failed_cases"]),
                            g["generation_s"],g["completion_tokens"],g["prompt_tokens"],
                            diag.get("wrong_values"),diag.get("max_abs_error"),diag.get("shape_mismatches")])
    stamp = digest(folder, artifacts(m,rows,sessions))
    score.write_json(folder/"complete.json", dict(version=protocol.VERSION, digest=stamp))
    return stats


def load(folder):
    m = read(folder/"manifest.json")
    projects = protocol.validate_manifest(m)
    rows = rows_from(folder)
    need([(r["id"],r["trial"]) for r in rows] == run.schedule(m), "Wrong schedule")
    sessions = reporting.read_sessions(folder)
    stamp = digest(folder, artifacts(m,rows,sessions))
    need(read(folder/"complete.json") == dict(version=protocol.VERSION, digest=stamp),
         "Completed evidence changed")
    evidence(folder, m, rows, projects)
    stats = summary(m, rows, sessions)
    need(read(folder/"scores.json") == stats, "Scores do not reproduce")
    return m, rows, stats


def pack(folder, out):
    m, rows, _ = load(folder)
    names = artifacts(m, rows, reporting.read_sessions(folder)) + ["complete.json"]
    with zipfile.ZipFile(out, "x", zipfile.ZIP_DEFLATED) as z:
        for name in sorted(names):
            z.write(folder/name, folder.name+"/"+name)


def compare(left, right, html=None):
    a,b = load(left), load(right)
    need(not a[0]["protocol"]["smoke"] and not b[0]["protocol"]["smoke"], "Smoke runs are unranked")
    need(a[0]["protocol_id"] == b[0]["protocol_id"], "Incompatible v3 protocols")
    need(read(left/"complete.json") != read(right/"complete.json"), "Same run on both sides")
    pair = {}
    for stage in STAGES:
        result = score.paired(a[:2],b[:2],stage)
        for label, saved in zip("AB",(a,b)):
            s = saved[2][stage]
            result[label+"_generation_s"] = s["generation_total_s"]
            result[label+"_robustness"] = s["robustness"]
            result[label+"_reliable_projects"] = s["reliable_projects"]
            result[label+"_uninterrupted"] = saved[2]["timing"]["uninterrupted"]
            result[label+"_memory"] = saved[2]["memory"]
        pair[stage] = result
    if html:
        with html.open("x", encoding="utf-8") as f:
            f.write(render([a,b],pair))
    return pair
