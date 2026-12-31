"""Offline two-round comparison views. Model letters always follow input order."""
from itertools import combinations
import math
import re
from string import ascii_uppercase

from controller.catalog import COLLECTION
from . import speed_charts as speed, throughput
from .report_parts import (DOMAINS, OUTCOMES, pack_title, brand, build_label, dial, duration, icon, mesh,
                           model_title, outcome, percent, project_time, stylesheet, text)


def letter(i):
    return f'<span class="letter">{ascii_uppercase[i]}</span>'


def name(run):
    return run["card"].get("model_name") or run.get("model") or run["label"]


def key(i, run):
    label = text(name(run))
    short = re.split(r"[- ](?=\d+(?:\.\d+)?b(?:$|-)|gsq-|ud-|nvfp)", str(name(run)), maxsplit=1, flags=re.I)[0]
    return f'<span class="name" title="{label}">{letter(i)}<span>{text(short)}</span></span>'


def heading(anchor, title, extra=""):
    return f'<div class="sectionhead"><h2 id="{anchor}">{title}</h2>{extra}</div>'


def switch(group, first=False):
    items = "".join(
        f'<label><input id="{group}-{stage}" type="radio" name="{group}" value="{stage}" {attr}>'
        f'<span>{label}</span></label>'
        for stage, label, attr in [("direct", "Budgeted", "checked" if first else ""),
                                   ("assisted", "Final", "" if first else "checked")])
    return f'<fieldset class="switch"><legend class="sr">Select {group} stage</legend>{items}</fieldset>'


def headline(runs, mode):
    first = runs[0]
    version = first.get("framework_version")
    badge = ""
    if version and all(r.get("framework_version") == version for r in runs):
        badge = f'<span class="version">v{text(version)}</span>'
    context = first["card"].get("context")
    tags = [("box", f"{len(runs)} runs"), ("loops", f'{first["overall"]["projects"]} projects each')]
    if type(context) is int and all(r["card"].get("context") == context for r in runs):
        size = f"{context//1024}K" if context % 1024 == 0 else f"{context:,}"
        tags.append(("ctx", f"{size} context"))
    tags.append(("flash", "16,384 tokens"))
    tags = "".join(f"<span>{icon(k)}{v}</span>" for k, v in tags)
    if all(r.get("protocol") for r in runs):
        status = f'<span class="match">{icon("first")}</span> Matched protocol'
    else:
        status = f'{icon("info")} Protocol unknown'
    return f'''<header id="overview"><div class="wrap top">
    <a class="brand" href="#overview" aria-label="CodingTrials overview">{brand()}{badge}</a>
    <nav aria-label="Report"><a href="#domains">Domains</a><a href="#speed">Throughput</a><a href="#efficiency">Efficiency</a>
    <a href="#pairs">Head to head</a><a href="#details">Details</a></nav>
    <a href="#details" class="date">{status}</a></div></header>
    <main class="wrap"><div class="mast">{mesh()}
    <div class="headline"><div class="kicker"><span>{pack_title(runs[0])}</span><i>/</i>{text(mode)}</div>
    <h1>Model <span>comparison</span></h1><div class="tags">{tags}</div></div></div>'''


def rate(style, num, total, unit):
    value = percent(num, total) if total else "—"
    desc = f"<strong>{num}/{total}</strong> {unit}" if total else "No recovery needed"
    return f'''<div class="rate {style}"><div><span>{OUTCOMES[style]}</span><b>{value}</b></div>
    <div class="track"><i style="width:{value if total else '0%'}"></i></div><p>{desc}</p></div>'''


def per_solve(r, total):
    solves = r["overall"]["final"]
    return total / solves if solves and total is not None else None


def card(i, r, calls):
    c = r["overall"]
    title, version = model_title(r)
    settings = r["card"]
    effort = str(settings.get("effort") or "").title()
    tags = [version, effort if effort != "Unknown" else ""]
    if settings.get("loops"):
        tags.append("Loops " + str(settings["loops"]))
    subtitle = " · ".join(text(s) for s in tags if s) or "Legacy CSV"
    failed = c["projects"] - c["final"]
    note = '<a class="flag" href="#sessions" title="Interrupted run">†</a>' if r["interrupted"] else ""
    active = r["active_s"]
    legacy = active is None
    clock = duration(c["round1_s"] + c["round2_s"] if legacy else active)
    per = per_solve(r, active)
    per = f"{per:.1f}<small> s</small>" if per is not None else "—"
    remaining = f'<strong>{failed}</strong> unsolved' if failed else '<b class="green">All solved</b>'
    first, _ = throughput.rounds(calls)
    value = f"{first.display} <small>tok/s</small>" if first.measured else "—"
    strip = (f'<a class="vx-strip" href="#speed"><span>{icon("flash")} Round 1 throughput</span>'
             f'<b>{value} {icon("enter")}</b></a>')
    return f'''<article class="panel model" aria-labelledby="model-{i}">
    <div class="modelhead">{letter(i)}<div><h2 id="model-{i}">{title}</h2><p>{subtitle}</p></div>
    <a class="remaining" href="#domains">{remaining} {icon("enter")}</a></div>
    <div class="modelbody">{dial(c, "hidden_rejections" in r)}<div class="rates">
    {rate("first", c["round1"], c["projects"], "projects")}
    {rate("recovery", c["recovered"], c["eligible"], "misses fixed")}</div></div>
    <div class="time"><div><span class="over">{icon("run")}{"Project time" if legacy else "Active time"}{note}</span>
    <b>{clock}</b></div><div><span class="over">Per solve{note}</span><b>{per}</b></div></div>{strip}</article>'''


def takeaway(runs):
    primary = runs[0].get("pack") in COLLECTION
    field = "round1" if primary else "final"
    best = max(r["overall"][field] for r in runs)
    total = runs[0]["overall"]["projects"]
    leaders = [i for i, r in enumerate(runs) if r["overall"][field] == best]
    letters = ", ".join(ascii_uppercase[i] for i in leaders)
    if len(leaders) > 1:
        summary = f"{letters} tied at {best}/{total}."
    else:
        summary = f"{letters} solved the most projects at {best}/{total}."
    extra = ""
    if primary:
        summary = "Round 1 · " + summary
        extra = "Final scores " + ", ".join(
            f'{ascii_uppercase[i]} {r["overall"]["final"]}/{total}' for i, r in enumerate(runs))
    elif len(leaders) == 2 and best:
        a, b = leaders
        times = [runs[i]["active_s"] for i in leaders]
        if all(times) and times[0] != times[1] and not any(runs[i]["interrupted"] for i in leaders):
            fast = a if times[0] < times[1] else b
            saved = 100 * (1 - min(times) / max(times))
            if saved >= 0.1:
                extra = f"{ascii_uppercase[fast]} used <strong>{saved:.1f}% less active time</strong> per solve."
    return f'''<div class="insight">{icon("focus")}<p><b>{summary}</b> {extra}</p>
    <a href="#efficiency">Compare efficiency {icon("enter")}</a></div>'''


def grid(runs, left, cells, style=""):
    head = f'<span class="over">{left}</span>'
    cols = "".join(f'<span>{key(i, r)}</span>' for i, r in enumerate(runs))
    return f'<div class="panel {style}"><div class="grid boardhead">{head}{cols}</div>{cells}</div>'


def column(i, r, value):
    return f'<span class="measure"><span class="mobile-name">{key(i, r)}</span>{value}</span>'


def domain_score(g, stage):
    n, direct = g["projects"], g["round1"]
    solved = g["final"] if stage == "assisted" else direct
    cls = "green" if solved == n else "salmon" if solved*2 < n else ""
    parts = ["first"]*direct + ["recovery"]*(solved-direct) + ["miss"]*(n-solved)
    marks = "".join(f'<i class="{kind}"></i>' for kind in parts)
    summary = f"{direct} budgeted, {solved-direct} recovered, {n-solved} unsolved"
    return f'''<span class="{stage} domresult" title="{summary}"><span class="bars" aria-hidden="true">{marks}</span>
    <span class="counts"><b>{solved}/{n}</b> <span class="{cls}">({percent(solved,n)})</span></span></span>'''


def project(row, stage):
    first = stage == "direct"
    style = outcome(row)
    if first and style == "recovery":
        style = "miss"
    time = row["round1_s"] if first else project_time(row)
    retries = row["retries"] if "retries" in row else len(row["requests"]) - 1
    r2 = row["round2_s"]
    r2 = "—" if r2 is None else f"{r2:.2f}"
    detail = f'R1 {row["round1_s"]:.2f} s'
    if not first and row["round2_s"] is not None:
        count = "1 retry" if retries == 1 else f"{retries} retries"
        detail += f' · R2 {r2} s · {count}'
    status = text(row[stage]["status"].replace("_", " "))
    return f'''<span class="{stage} taskmarks">
    <span class="tile {style}" title="{status}">{icon(style)}<span class="sr">{status}</span></span>
    <span class="tasktext">{OUTCOMES[style]}<small>{detail}</small></span><b>{time:.2f} s</b></span>'''


def domain_note(runs, domains, stage):
    field = "final" if stage == "assisted" else "round1"
    gaps = {}
    for d in domains:
        counts = [r["domains"][d][field] for r in runs]
        gaps[d] = (max(counts)-min(counts)) / runs[0]["domains"][d]["projects"]
    gap = max(gaps.values())
    widest = ", ".join(d for d in domains if gaps[d] == gap)
    message = (f"The widest gap was in <b>{widest}</b> at {gap*100:.1f} percentage points."
               if gap else "The runs have equal scores in every domain.")
    return f'<p class="{stage}">{message}</p>'


def domain_rows(name, summary, rows, style="domain"):
    return f'''<details class="{style}"><summary class="grid">
        <span class="domainname"><svg class="chev" viewBox="0 0 16 16" stroke="currentColor"
        fill="none" stroke-width="1.8" aria-hidden="true"><path d="m6 3.5 4.5 4.5L6 12.5"/></svg>
        {icon(name)}{name}</span>{summary}</summary><div class="items">{"".join(rows)}</div></details>'''


def domains(runs):
    controls = ('<div class="actions"><div class="legend">' +
                ''.join(f'<span class="{kind}-key"><i class="{kind}"></i>{label}</span>'
                        for kind, label in OUTCOMES.items()) + '</div>' + switch('domain', 'hidden_rejections' in runs[0]) + '</div>')
    by_id = [{t["id"]: t for t in r["trials"]} for r in runs]
    stages = ("direct", "assisted")
    parts = []
    names = [name for name in DOMAINS.values() if name in runs[0]["domains"]]
    for name in names:
        summary = "".join(column(i, r, "".join(domain_score(r["domains"][name], s) for s in stages))
                          for i, r in enumerate(runs))
        ids = sorted(uid for uid in by_id[0] if DOMAINS[uid[:2]] == name)
        rows = []
        for uid in ids:
            values = "".join(column(i, r, "".join(project(by_id[i][uid], s) for s in stages))
                             for i, r in enumerate(runs))
            rows.append(f'<div class="grid proj"><span class="projectid">{text(uid)}</span>{values}</div>')
        parts.append(domain_rows(name, summary, rows))
    findings = "".join(domain_note(runs, names, s) for s in stages)
    parts.append(f'<div class="finding">{icon("focus")}{findings}<small>Expand a domain for project times.</small></div>')
    board = grid(runs, "Domain", "".join(parts), "board")
    return f'<section class="domainset">{heading("domains","Domain results",controls)}{board}</section>'


def speed_meter(summary, stage, peak):
    if not summary.count:
        return f'<span class="vx-none {stage}">No retries</span>'
    coverage = (f"{summary.measured}/{summary.count}" if summary.measured != summary.count
                else f"{summary.count} " + ("call" if summary.count == 1 else "calls"))
    hover = (f"{summary.tokens:,} measured completion tokens · {summary.seconds:.2f} s · "
             f"{summary.measured}/{summary.count} measured requests")
    width = (summary.rate or 0) / peak * 100
    return f'''<span class="vx-meter {stage}" title="{hover}">
    <span class="vx-track"><i style="width:{width:.3f}%"></i></span>
    <b>{summary.display}</b><small>{coverage}</small></span>'''


def speed_board(runs, calls):
    if not any(calls):
        return f'<section id="speed">{speed.heading(False)}<p class="note">{speed.LEGACY}</p></section>'
    # Use one axis across all projects, domains, rounds and models.
    fastest = max((c.rate for group in calls for c in group if c.rate is not None), default=0)
    unit = 10 ** math.floor(math.log10(fastest)) / 2 if fastest else 1
    peak = math.ceil(fastest / unit) * unit if fastest else 1
    recovery = any(c.retry for group in calls for c in group)

    def cells(groups):
        parts = []
        for i, (first, retry) in enumerate(groups):
            if not calls[i]:
                value = '<span class="vx-none">Unavailable</span>'
            else:
                value = speed_meter(first, "vx-first", peak) + speed_meter(retry, "vx-retry", peak)
            parts.append(column(i, runs[i], value))
        return "".join(parts)

    totals = [throughput.rounds(group) for group in calls]
    body = [f'<div class="grid vx-all"><span class="domainname">Overall</span>{cells(totals)}</div>']
    for domain in DOMAINS.values():
        if domain not in runs[0]["domains"]:
            continue
        selected = [[c for c in group if c.domain == domain] for group in calls]
        summary = cells([throughput.rounds(group) for group in selected])
        ids = sorted(t["id"] for t in runs[0]["trials"] if DOMAINS[t["id"][:2]] == domain)
        items = []
        for uid in ids:
            values = cells([throughput.rounds([c for c in group if c.project == uid]) for group in selected])
            items.append(f'<div class="grid proj"><span class="projectid">{text(uid)}</span>{values}</div>')
        body.append(domain_rows(domain, summary, items, "domain speed-domain"))

    firsts = [pair[0] for pair in totals]
    note = "Compare Round 1 on the same projects. Check coverage before comparing rates."
    if all(t.measured == t.count and t.count for t in firsts):
        best = max(t.rate for t in firsts)
        leaders = [i for i, t in enumerate(firsts) if t.rate == best]
        if len(leaders) == 1:
            i = leaders[0]
            note = (f'<b>{ascii_uppercase[i]} led Round 1 throughput</b> at {best:.1f} tok/s '
                    f'and solved {runs[i]["overall"]["round1"]}/{firsts[i].count} on the first attempt.')
    body.append(f'''<div class="finding">{icon("focus")}<p class="vx-first">{note}</p>
    <p class="vx-retry"><b>Recovery workloads differ.</b> Only misses enter recovery, possibly with multiple retries.</p>
    <small>Expand a domain for project rates.</small></div>''')
    scale = f"All bars use a 0–{peak:g} tok/s scale. " if fastest else ""
    return f'''<section id="speed">{speed.heading(recovery)}{grid(runs, "Tok/s", "".join(body), "board")}
    <p class="vx-caption">{scale}{speed.CAPTION} Tokenizers can differ across models.</p></section>'''


def efficiency(runs):
    charts = []
    for symbol, title, unit, field, fmt in [
        ("run", "Active time", "s", "active_s", ".1f"),
        ("effort", "Completion tokens", "", "completion_tokens", ",.0f"),
        ("energy", "GPU energy", "Wh", "estimated_gpu_wh", ".2f")]:
        values = [per_solve(r, r["telemetry"].get(field) if symbol == "energy" else r.get(field)) for r in runs]
        peak = max((v for v in values if v is not None), default=0)
        rows = []
        for i, value in enumerate(values):
            amount = "—" if value is None else f'{value:{fmt}}<small> {unit}</small>'
            width = 100 * value / peak if peak and value is not None else 0
            rows.append(f'''<div class="costline">{key(i, runs[i])}
            <span class="meter"><i style="width:{width:.3f}%"></i></span><b>{amount}</b></div>''')
        charts.append(f'<section class="panel cost"><h3>{icon(symbol)}{title}</h3>{"".join(rows)}</section>')
    notes = ["Each total includes unsuccessful attempts. A dash means no solves or no recorded value."]
    interrupted = [ascii_uppercase[i] for i, r in enumerate(runs) if r["interrupted"]]
    if interrupted:
        notes.append(f'<b>† {", ".join(interrupted)}</b> · Interrupted run. Timing and energy span multiple sessions.')
    sub = '<span class="muted">Lower is better · GPU energy is estimated</span>'
    return f'''<section>{heading("efficiency", "Cost per final solve", sub)}
    <div class="cards">{"".join(charts)}</div><p class="note" id="sessions">{" ".join(notes)}</p></section>'''


def signed(value):
    return f"{value:+.1f}".replace("-", "−").removesuffix(".0") if value else "0"


def differences(runs, stage):
    """Descriptive differences only for unranked or legacy project sets."""
    solved = [{t["id"]: t[stage]["solved"] for t in r["trials"]} for r in runs]
    for a, b in combinations(range(len(runs)), 2):
        gaps = [solved[b][k] - v for k, v in solved[a].items()]
        yield dict(a=a, b=b, overall=dict(delta_pp=100*sum(gaps)/len(gaps), interval95_pp=None,
                                         wins=gaps.count(1), ties=gaps.count(0), losses=gaps.count(-1)))


def contrast(pair, runs, effort_pairs):
    a, b, stats = pair["a"], pair["b"], pair["overall"]
    effort = '<small>Effort</small>' if [a, b] in effort_pairs else ''
    delta = stats["delta_pp"]
    limits, whisker = "—", ""
    if stats["interval95_pp"]:
        lo, hi = stats["interval95_pp"]
        limits = f"[{signed(lo)}, {signed(hi)}]"
        whisker = f'<i style="left:{50+lo/2}%;width:{(hi-lo)/2}%"></i>'
    return f'''<div class="forest">
    <span class="vs">{key(b, runs[b])}<i>−</i>{key(a, runs[a])}{effort}</span>
    <span class="shift">{signed(delta)} <small>pp</small></span>
    <span class="axisgraph" aria-hidden="true">{whisker}<b style="left:{50+delta/2}%"></b></span>
    <span class="limits">{limits}</span>
    <span class="wins">{stats["wins"]} / {stats["ties"]} / {stats["losses"]}</span></div>'''


def pairs(data):
    runs = data["runs"]
    paired = data.get("paired")
    sections = []
    for stage in ("direct", "assisted"):
        group = paired["stages"][stage]["pairs"] if paired else differences(runs, stage)
        rows = "".join(contrast(p, runs, data.get("effort_pairs", [])) for p in group)
        sections.append(f'<div class="{stage} pairrows">{rows}</div>')
    note = (f'The 95% intervals use {paired["draws"]:,} paired project resamples within domains. '
            'They describe sensitivity to the projects chosen. Repeatability across generations is unknown.'
            if paired else 'Intervals require matching full ranked runs with protocol metadata.')
    ticks = "".join(f'<span>{signed(n)}</span>' for n in (-100, -50, 0, 50, 100))
    return f'''<section class="pairset">{heading("pairs","Head to head",switch("pair", "hidden_rejections" in runs[0]))}
    <div class="panel overview"><div class="forest bandhead"><span>Run difference</span><span>Score gap</span>
    <span class="ticks">{ticks}</span><span>95% interval</span><span>Win / Tie / Loss</span></div>
    {"".join(sections)}<div class="finding">{icon("info")}<p>Each gap is the first run shown minus the second,
    in percentage points. Wins, ties and losses count projects from the first run’s perspective. {note}</p></div>
    </div></section>'''


def measure(value, unit):
    return f"{value:,.1f} {unit}" if value is not None else "—"


def metrics(r):
    c = r["overall"]
    yield "Run label", r["label"]
    yield "Served model", r.get("model")
    for label, k in [("Model name", "model_name"), ("Version", "model_version"), ("Reasoning", "effort"),
                     ("Context", "context"), ("Drafting", "drafting"), ("Loops", "loops"),
                     ("Read pictures", "pictures"), ("Strata Desktop", "strata_version"),
                     ("Engine", "engine_version"), ("Date", "date")]:
        yield label, r["card"].get(k)
    yield "Framework", build_label(r)
    yield "Protocol", r.get("protocol")
    yield "Budgeted", c["round1"]
    yield "Recovered", c["recovered"]
    yield "Final", c["final"]
    if "hidden_rejections" in r:
        yield "Hidden rejections", r["hidden_rejections"]
    yield "Requests", r["requests"]
    yield "Retries", r["requests"] - c["projects"]
    yield "Completion tokens", r.get("completion_tokens")
    seconds = c["round1_model_s"] + c["round2_model_s"]
    tokens = r.get("completion_tokens")
    yield "Completion throughput", measure(tokens/seconds if seconds and tokens is not None else None, "tok/s")
    for title, group in zip(("Round 1", "Recovery"), throughput.rounds(throughput.requests(r["trials"]))):
        yield title + " throughput", (f"{group.display} tok/s · {group.measured}/{group.count} measured"
                                     if group.count else None)
        yield title + " draft acceptance", (f"{group.acceptance:.1f}% · {group.drafts}/{group.count} reported"
                                             if group.acceptance is not None else None)
    yield "Round 1 model time", measure(c["round1_model_s"], "s")
    yield "Round 2 model time", measure(c["round2_model_s"] if c["eligible"] else None, "s")
    yield "Summed project time", measure(c["round1_s"] + c["round2_s"], "s")
    yield "Active time", measure(r["active_s"], "s")
    yield "Total run time", measure(r["elapsed_s"], "s")
    yield "Sessions", r.get("sessions")
    yield "Seeds unreported", r.get("seed_unreported")
    yield "Seed mismatches", r.get("seed_mismatch")
    for label, field, unit in [("Peak GPU memory", "peak_used_mib", "MiB"),
                               ("Peak GPU temperature", "peak_gpu_c", "°C"),
                               ("Peak GPU power", "peak_gpu_w", "W"),
                               ("Min. available RAM", "min_available_ram_mib", "MiB"),
                               ("Estimated GPU energy", "estimated_gpu_wh", "Wh")]:
        yield label, measure(r["telemetry"].get(field), unit)
    for i, revision in enumerate(r.get("revisions", []), 1):
        yield f"Session {i} commit", (revision or {}).get("commit")
        yield f"Session {i} release SHA-256", (revision or {}).get("release_sha256")


def details(runs, mode):
    fields = [dict(metrics(r)) for r in runs]
    rows = []
    # Interrupted runs may have more sessions than the first run.
    for title in dict.fromkeys(k for row in fields for k in row):
        cells = "".join(column(i, r, f'<span>{text(fields[i].get(title))}</span>') for i, r in enumerate(runs))
        rows.append(f'<div class="grid detailrow"><b>{title}</b>{cells}</div>')
    heading_html = heading("details", "Run details", f'<span class="muted">{text(mode)}</span>')
    full = sorted({d for r in runs for d in r["expand_next"]})
    next_pack = f' Increase project count and difficulty next release for {", ".join(full)}.' if full else ""
    return f'''<section>{heading_html}{grid(runs, "Metric", "".join(rows), "details")}
    <p class="note">Recovery rates use all budgeted misses. Project times include grading.
    Total run time includes downtime. Throughput uses seconds spent on model requests.{next_pack}</p></section>'''


def render_comparison(data, mode):
    runs = data["runs"]
    n = len(runs)
    if not 2 <= n <= 26:
        raise ValueError("Compare 2 to 26 different runs")
    layout = "many" if n > 4 else f"cols-{n}"
    warning = ""
    if not all(r.get("protocol") for r in runs):
        warning = ('<p class="note"><b>Legacy CSV.</b> Only project IDs can be matched across these runs. '
                   'Summed project time excludes run overhead. Protocol equivalence is unknown.</p>')
    calls = [throughput.requests(r["trials"]) for r in runs]
    cards = "".join(card(i, r, calls[i]) for i, r in enumerate(runs))
    return f'''<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="color-scheme" content="dark">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'">
<title>Model comparison · {pack_title(runs[0])} · CodingTrials</title>
<style>{stylesheet("comparison.css")}</style></head>
<body class="{layout}" style="--runs:{n}">{headline(runs, mode)}{warning}
<div class="cards leading">{cards}</div>{takeaway(runs)}
{domains(runs)}{speed_board(runs, calls)}{efficiency(runs)}{pairs(data)}{details(runs, mode)}
<footer><span>CodingTrials · {pack_title(runs[0])} · {text(mode)}</span>
<a href="#overview">Back to top {icon("up")}</a></footer></main></body></html>'''
