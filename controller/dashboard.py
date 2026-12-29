"""Portable, allowlisted views of CodingTrials results. Never execute saved submissions."""

from collections import Counter
from contextlib import contextmanager
from html import escape
import json
from math import ceil
from pathlib import Path
from statistics import median

from tools.operations import need

from .core import protocol as core, results as evidence
from .core.catalog import CORE
from . import challenge, comparison, protocol, scope

SCHEMA = "codingtrials.dashboard/1"
ASSETS = Path(__file__).with_name("assets")
STAGES = ("direct", "assisted")


def stage_data(rows, summary):
    times = sorted(g["generation_s"] for g in rows)
    # Both versions compute the authoritative scores. Carry them through as recorded.
    domains = {name: {key: d[key] for key in ("score", "solved", "attempts")}
               for name, d in summary["domains"].items()}
    return dict(score=summary["score"], solved=summary["solved"], attempts=summary["attempts"],
                reliable_projects=summary["reliable_projects"], domains=domains,
                status_counts=dict(Counter(g["status"] for g in rows)),
                core_solved=sum(not any(i < CORE for i in g["failed_cases"]) for g in rows),
                median_s=round(median(times), 4), p95_s=round(times[ceil(0.95 * len(times))-1], 4))


def run_data(m, rows, stats):
    legacy = m["protocol"]["version"] == core.VERSION
    timing = stats["timing"] if legacy else stats
    calls = [call for r in rows for call in r["requests"].values()]

    def tokens(key):
        return sum(c[key] for c in calls) if all(type(c.get(key)) is int for c in calls) else None

    def grade(g):
        return dict(status=g["status"], passed=g["passed"], total=g["total"],
                    seconds=round(g["generation_s"], 4),
                    stress_failed=sum(i >= CORE for i in g["failed_cases"]))

    # Do not copy prompts, answers, outputs, file paths, endpoints or host information.
    trials = [dict(id=r["id"], trial=r["trial"], selected=r["selected"],
                   attempted="repair" in r["requests"], **{s: grade(r[s]) for s in STAGES})
              for r in rows]
    return dict(label=m["label"], model=m["model"], quantization=m["quantization"],
                sessions=timing["sessions"],
                active_s=timing["measured_active_s" if legacy else "active_s"],
                peak_mib=stats["memory"]["peak_used_mib"] if legacy else stats["peak_mib"],
                requests=len(calls), request_s=round(sum(c["generation_s"] for c in calls), 4),
                prompt_tokens=tokens("prompt_tokens"), completion_tokens=tokens("completion_tokens"),
                repairs=dict(attempted=len(calls)-len(rows),
                             accepted=sum(r["selected"] == "repair" for r in rows),
                             fixes=sum(not r["direct"]["solved"] and r["assisted"]["solved"] for r in rows),
                             regressions=sum(r["direct"]["solved"] and not r["assisted"]["solved"] for r in rows)),
                trials=trials, **{s: stage_data([r[s] for r in rows], stats[s]) for s in STAGES})


def build(records, folders=None):
    first = records[0][0]
    p = first["protocol"]
    for other, _, _ in records[1:]:
        need(not p["smoke"] and not other["protocol"]["smoke"], "Smoke runs are unranked")
        need("study" not in p and "study" not in other["protocol"], "Unranked studies use budget-report")
        need(first["protocol_id"] == other["protocol_id"],
             "Incompatible runs. Use identical protocols and domains.")
    hard = p.get("pack") == challenge.PACK
    available = challenge.DOMAINS if hard else scope.CORE
    domains = [scope.DOMAINS[k].title for k in scope.choose(p.get("domain", "all"), available)]
    projects = [{key: t[key] for key in ("id", "domain", "title", "lang", "difficulty")}
                for t in p["tasks"]]
    # Historical exports must continue reproducing their original sealed JSON.
    extras = dict(pack=p["pack"]) if p.get("pack") in ("challenge-1", "challenge-2", "challenge-3", "complete") else {}
    if "difficulty" in p:
        extras["difficulty"] = p["difficulty"]
    if "study" in p:
        extras.update(study=p["study"], max_tokens=p["max_tokens"], timeout_s=p["timeout_s"])
    data = dict(schema=SCHEMA, version=p["version"], protocol_id=first["protocol_id"], **extras,
                domain=p.get("domain", "all"), domains=domains, smoke=p["smoke"],
                context=p["context"], repeats=p["repeats"], projects=projects,
                runs=[run_data(*record) for record in records])
    if len(records) > 1:
        data["statistics"] = comparison.analyze(data)
    if folders is not None:
        from . import calibration, diagnostics
        for run, (m, rows, stats), folder in zip(data["runs"], records, folders, strict=True):
            diagnostics.enrich(run, m, rows, folder)
            if "device" in stats:
                run["device"] = stats["device"]
            if p["version"] in (protocol.VERSION, protocol.PREVIEW6, protocol.PREVIEW5):
                diagnostics.request_details(run, rows)
        if (not p["smoke"] and len(records) >= 2
                and len({run["model"] for run in data["runs"]}) == len(records)):
            data["calibration"] = calibration.summarize(data)
    return data


def sealed(folder, manifest, rows, stats):
    # Reproduce historical sidecars exactly. Standalone exports can add new diagnostics.
    historical = (protocol.PREVIOUS, protocol.PRIOR_DASHBOARD, protocol.PRIOR_CHALLENGE)
    folders = None if manifest["protocol"]["version"] in historical else [folder]
    return build([(manifest, rows, stats)], folders)


def fallback(data):
    """Keep the main scores readable in previews that disable JavaScript."""
    rows = []
    for run in data["runs"]:
        lines = [(d, [run[s]["domains"][d] for s in STAGES]) for d in data["domains"]]
        if data["domain"] == "all":
            lines.append(("Overall", [run[s] for s in STAGES]))
        for domain, pair in lines:
            values = [run["label"], domain]
            values.extend(f"{g['score']:.2f}% ({g['solved']}/{g['attempts']})" for g in pair)
            rows.append("<tr>" + "".join(f"<td>{escape(v)}</td>" for v in values) + "</tr>")
    return "".join(rows)


def render(data):
    def asset(name):
        return (ASSETS / name).read_text(encoding="utf-8")

    title = ("Challenge · " + scope.title(data["domain"], "challenge")
             if data.get("pack") == challenge.PACK else scope.title(data["domain"]))
    if data.get("pack") in ("challenge-2", "challenge-3", "complete"):
        title = data["pack"].replace("-", " ").title() + " · " + title
    if data.get("difficulty"):
        title += " · " + data["difficulty"].title()
    if data.get("study"):
        title += f" · Unranked study · {data['max_tokens']} tokens"
    if data["smoke"]:
        title += " · Unranked smoke"
    # An HTML parser recognizes script end tags even inside a JSON string.
    payload = json.dumps(data, ensure_ascii=True, allow_nan=False, separators=(",", ":"))
    payload = payload.replace("<", r"\u003c").replace(">", r"\u003e").replace("&", r"\u0026")
    page = asset("dashboard.html").replace("@@STYLE@@", asset("dashboard.css"))
    page = page.replace("@@SCRIPT@@", asset("dashboard.js")).replace("@@SCOPE@@", escape(title))
    before, after = page.split("@@DATA@@")
    return before.replace("@@TABLE@@", fallback(data)) + payload + after


@contextmanager
def create(path):
    # If writing the second file fails, remove only our own incomplete output.
    f = path.open("x", encoding="utf-8")
    try:
        with f:
            yield f
    except BaseException:
        path.unlink(missing_ok=True)
        raise


def verified_data(folders, out=None):
    """Rebuild a standalone report from verified folders, without modifying them."""
    from . import report
    records, seen = [], set()
    for folder in folders:
        need(out is None or not out.resolve().is_relative_to(folder.resolve()), "Write outside the input runs")
        receipt = evidence.read(folder / "complete.json")
        need(receipt["digest"] not in seen, "Duplicate run")
        seen.add(receipt["digest"])
        load = evidence.load if receipt["version"] == core.VERSION else report.load
        records.append(load(folder))
    return build(records, folders)


def export(folders, out):
    need(out.suffix.lower() == ".html", "Choose a new .html file for --out")
    data = verified_data(folders, out)
    page = render(data)
    with create(out.with_suffix(".json")) as sidecar, create(out) as html:
        json.dump(data, sidecar, indent=2, allow_nan=False)
        sidecar.write("\n")
        html.write(page)
