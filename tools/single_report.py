"""One script-free scorecard for both sealed two-round runs and CSV previews."""
from datetime import date
import math
import re

from controller.catalog import recovery_seconds

from . import speed_charts as speed, throughput
from .report_parts import (DOMAINS, OUTCOMES, pack_title, brand, build_label, dial, duration, icon, mesh,
                           model_title, outcome, percent, project_time, stylesheet, text)


def masthead(run, mode):
    card = run["card"]
    title, version = model_title(run)
    when = card.get("date")
    if when:
        when = date.fromisoformat(str(when)).strftime("%d %b %Y")
    context = card.get("context")
    tags = []
    if type(context) is int and context > 0:
        context = f"{context//1024}K" if context % 1024 == 0 else f"{context:,}"
    for key, value, template in (
        ("box", version, "{}"), ("effort", str(card.get("effort") or "").capitalize(), "{} reasoning"),
        ("ctx", context, "{} context"), ("flash", card.get("drafting"), "{}"),
        ("loops", card.get("loops"), "Loops {}"),
    ):
        if value:
            tags.append(f'<span>{icon(key)}<b>{text(template.format(value))}</b></span>')
    release = run.get("framework_version")
    badge = f'<span class="version">v{text(release)}</span>' if release else ""
    calendar = f'<span class="date">{icon("date")} {text(when)}</span>' if when else ""
    return f'''<header id="overview"><div class="wrap top">
    <a class="brand" href="#overview" aria-label="CodingTrials overview">{brand()}{badge}</a>
    <nav aria-label="Report"><a href="#domains">Domains</a><a href="#speed">Throughput</a><a href="#projects">Projects</a>
    <a href="#details">Details</a></nav>{calendar}</div></header>
    <main class="wrap">
    <div class="mast">{mesh()}
    <div class="headline"><div class="kicker"><span>{pack_title(run)}</span><i>/</i>
    <a class="sourcejump" href="#details" title="{text(mode)}">{text(mode.split(" · ")[0])} {icon("info")}</a></div>
    <h1>{title}</h1><div class="tags">{"".join(tags)}</div></div></div>'''


def stage(style, solved, total, pack=None):
    name = OUTCOMES[style]
    rate = percent(solved, total) if total else "—"
    if total:
        caption = "projects" if style == "first" else "misses fixed"
        label = f"{solved}/{total} {name.lower()} ({rate})"
        result = f"<strong>{solved}/{total} <span>{caption}</span></strong>"
    else:
        label = "No recovery needed"
        result = f"<strong>{label}</strong>"
    limit = "16,384 tokens each" if style == "first" else f"{recovery_seconds(pack)} s per miss"
    width = solved * 100 / total if total else 0
    return f'''<div class="round {style}" role="group" aria-label="{label}">
    <div class="roundlabel"><span><i class="swatch"></i>{name}</span><b>{rate}</b></div>
    <div class="track"><div style="width:{width:.5f}%"></div></div>
    <div class="roundinfo">{result}<span>{limit}</span></div></div>'''


def project_bars(rows):
    # Round up to a legible time scale. Long or interrupted projects may exceed 360 s.
    peak = max(1, max(map(project_time, rows)))
    unit = 10 ** math.floor(math.log10(peak))
    maximum = math.ceil(peak / unit) * unit
    bars = []
    for row in rows:
        t, style, key = project_time(row), outcome(row), text(row["id"])
        hint = f'{key} · {t:.1f} s'
        bars.append(f'''<a href="#{key}" aria-label="{hint} · {OUTCOMES[style]}" class="barlink {style}">
            <span class="bar" style="height:{t/maximum*100:.6f}%"></span>
            <span class="hint" aria-hidden="true">{hint}<br>{OUTCOMES[style]}</span></a>''')
    axis = (f"<span>01</span><span>Time per project</span><span>{len(rows):02d}</span>"
            if len(rows) > 1 else '<span class="single">Project time</span>')
    return f'''<div class="pwrap">
    <div class="yticks" aria-hidden="true"><span>{maximum}s</span><span>{maximum/2:g}s</span><span>0s</span></div>
    <div class="plot" role="group" aria-label="Project durations in run order including grading"
    style="--projects:{len(rows)}">{"".join(bars)}</div></div><div class="axis">{axis}</div>'''


def misses(rows):
    missing = [row for row in rows if outcome(row) == "miss"]
    if not missing:
        return f'<div class="onlymiss allpass"><span>{icon("first")} All projects solved</span></div>'
    one = len(missing) == 1
    target = text(missing[0]["id"]) if one else "show-miss"
    label = target if one else "View projects"
    return (f'<a href="#{target}" class="onlymiss"><span><i class="swatch"></i>{len(missing)} unsolved</span>'
            f'<span>{label} {icon("enter")}</span></a>')


def overview(run):
    c = run["overall"]
    elapsed = run["elapsed_s"]
    legacy = elapsed is None
    clock = duration(c["round1_s"] + c["round2_s"] if legacy else elapsed)
    per_solve = f'{elapsed / c["final"]:.1f} s' if not legacy and c["final"] else "—"
    size = "long" if len(clock) > 8 else "regular"
    formatted = re.sub(r"([hms])", r"<small>\1</small>", clock)
    requests = run["requests"]
    header = ""
    if "hidden_rejections" in run:
        active = f'{run["active_s"]/c["final"]:.1f} s' if c["final"] else "—"
        header = (f'<p class="over">Round 1 is primary · Final {c["final"]}/{c["projects"]} · '
                  f'{active} active per final solve · Development passes rejected by hidden checks '
                  f'{run["hidden_rejections"]}</p>')
    return f'''{header}<section class="summary panel" aria-label="Benchmark results">
    <div class="score">{dial(c, "hidden_rejections" in run)}</div>
    <div class="stages">{stage("first",c["round1"],c["projects"])}
    {stage("recovery",c["recovered"],c["eligible"],run.get("pack"))}{misses(run["trials"])}</div>
    <div class="runtime"><div class="runtimehead"><span class="over">{icon("run")}
    {"Project time" if legacy else "Total run time"}</span>
    <span class="count">{requests} {"request" if requests == 1 else "requests"}</span></div>
    <div class="runnums"><strong class="{size}">{formatted}</strong>
    <div><b>{per_solve}</b><span>per solve</span></div></div>
    {project_bars(run["trials"])}</div></section>'''


def warning(run):
    if run["elapsed_s"] is None:
        c = run["overall"]
        label = f'{c["round1_s"] + c["round2_s"]:.1f} s summed project time · wall clock unavailable'
    elif run["interrupted"]:
        label = "Interrupted run. Timing and energy span multiple sessions."
    else:
        return ""
    return f'<p class="note warning">{label}</p>'


def time_bar(first, second, peak, style):
    scale = 100 / peak if peak else 0
    return (f'<span class="{style}" aria-hidden="true"><i style="width:{first*scale:.5f}%"></i>'
            f'<i style="width:{(second or 0)*scale:.5f}%"></i></span>')


def tile(row):
    state = outcome(row)
    task = text(row["id"])
    hint = f"{task} · {OUTCOMES[state]} · {project_time(row):.1f} s"
    return (f'<a href="#{task}" class="stamp {state}" aria-label="{hint}">{icon(state)}'
            f'<span class="hint" aria-hidden="true">{hint}</span></a>')


def finding(run):
    groups = run["domains"]
    rows = run["trials"]
    recovery = run["overall"]["round2_s"]
    notes = []
    if recovery and len(groups) > 1:
        most = max(g["round2_s"] for g in groups.values())
        leaders = [text(name) for name, g in groups.items() if g["round2_s"] == most]
        if len(leaders) == 1:
            notes.append(f"<b>{leaders[0]}</b> took {percent(most, recovery)} of recovery time.")
    missed = [r for r in rows if outcome(r) == "miss"]
    if len(missed) == 1:
        key = text(missed[0]["id"])
        notes.append(f'<a href="#{key}">{key}</a> was the only project still unsolved after recovery.')
    elif not missed and recovery:
        notes.append("Recovery solved every first-round miss.")
    if not notes:
        return ""
    return f'<div class="finding">{icon("focus")}<p>{" ".join(notes)}</p></div>'


def domain_table(run):
    legend = "".join(f'<span><i class="swatch {kind}"></i>{label}</span>' for kind, label in OUTCOMES.items())
    groups = run["domains"]
    peak = max(g["round1_s"] + g["round2_s"] for g in groups.values())
    body = []
    for prefix, domain in DOMAINS.items():
        if domain not in groups:
            continue
        g = groups[domain]
        trials = sorted((r for r in run["trials"] if r["id"].startswith(prefix)), key=lambda r: r["id"])
        rate, _ = throughput.rounds(throughput.requests(trials))
        inline = (f'<a class="vx-inline" href="#speed">R1 · {rate.display} tok/s</a>' if rate.count else "")
        recovered = f'{g["recovered"]}/{g["eligible"]}' if g["eligible"] else "—"
        final, total = g["final"], g["projects"]
        score = f"{final}/{total} ({percent(final, total)})"
        first, second = g["round1_s"], g["round2_s"]
        minutes, seconds = divmod(round(first + second), 60)
        timed = f"{second:.1f} s" if g["eligible"] else "—"
        body.append(f'''<tr><th scope="row"><span class="domainname">{icon(domain)}{domain}</span>{inline}</th>
        <td class="tiles"><div>{"".join(tile(row) for row in trials)}</div></td>
        <td class="budget" data-title="Budgeted">{g["round1"]}/{total}</td>
        <td class="rec" data-title="Recovered">{recovered}</td>
        <td class="dscore {"perfect" if final == total else "partial"}" aria-label="Final {score}">
        {final}/{total} <span>({percent(final, total)})</span></td>
        <td class="dtime"><div class="timeplot">{time_bar(first, second, peak, "timebar")}
        <span class="totaltime">{minutes:02d}:{seconds:02d}</span></div>
        <div class="split"><span>R1 {first:.1f} s</span><span>R2 {timed}</span></div></td></tr>''')
    return f'''<section id="domains" aria-labelledby="dhead">
    <div class="sectionhead"><h2 id="dhead">Domain results</h2><div class="legend">{legend}</div></div>
    <div class="panel domains"><table>
    <thead><tr><th>Domain</th><th class="tiles">Projects</th><th>Budgeted</th>
    <th aria-label="Recovered out of eligible">Recovered</th><th>Final</th>
    <th class="dtime">Time by round <span>mm:ss</span></th></tr></thead>
    <tbody>{"".join(body)}</tbody></table>{finding(run)}</div></section>'''


def project_row(row, peak):
    key = text(row["id"])
    domain = DOMAINS[row["id"][:2]]
    style = outcome(row)
    retries = row["retries"] if "retries" in row else len(row["requests"]) - 1
    first, second = row["round1_s"], row["round2_s"]
    r1, r2 = throughput.rounds(throughput.requests([row]))
    status = row["direct"]["status"]
    initial = "Runtime error" if status == "run_error" else text(status.replace("_", " ").capitalize())
    timed = f"{second:.2f} s" if second is not None else "—"
    label = "Deadline" if style == "miss" else OUTCOMES[style]
    return f'''<tr id="{key}" class="r-{style}" tabindex="-1">
    <th scope="row"><span class="task">{key}</span><span class="which">{domain}</span></th>
    <td class="outcome"><span class="{style}">{icon(style)}{label}</span></td>
    <td class="initial" data-title="First result">{initial}</td>
    <td class="projectplot">{time_bar(first, second, peak, "smtrack")}</td>
    <td class="num rone" data-title="Round 1">{first:.2f} s{speed.project_speed(r1)}</td>
    <td class="num rtwo" data-title="Round 2">{timed}{speed.project_speed(r2)}</td>
    <td class="num retries" data-title="Retries">{retries}</td>
    <td class="num totals" data-title="Total">{project_time(row):.2f} s</td></tr>'''


def project_table(run):
    c = run["overall"]
    rows = sorted(run["trials"], key=project_time, reverse=True)
    peak = project_time(rows[0])
    counts = dict(all=c["projects"], first=c["round1"], recovery=c["recovered"], miss=c["projects"]-c["final"])
    filters = "".join(f'<a id="show-{k}" href="#show-{k}">{OUTCOMES.get(k, "All")} <span>{n}</span></a>'
                      for k, n in counts.items() if n)
    return f'''<section id="projects" aria-labelledby="phead">
    <div class="sectionhead"><h2 id="phead">Project timing and speed</h2>
    <div class="filters" role="group" aria-label="Filter by outcome">{filters}</div></div>
    <div class="panel breakdown"><table><thead><tr>
    <th>Project</th><th>Outcome</th><th>First result</th><th class="projectplot">Time by round</th>
    <th class="num"><i class="swatch first"></i>Round 1</th>
    <th class="num"><i class="swatch recovery"></i>Round 2</th>
    <th class="num retries">Retries</th><th class="num totals" aria-sort="descending">Total ↓</th></tr></thead>
    <tbody>{"".join(project_row(row, peak) for row in rows)}</tbody></table>
    <div class="finding">{icon("info")}<p>Project times include grading. Rates use only model request time.
    Each missed project gets one
    {recovery_seconds(run.get("pack"))}-second recovery window, shared across retries. A submission made before the deadline can
    finish grading later. A dash means the project skipped recovery.</p></div></div></section>'''


def hardware(telemetry):
    metrics = (
        ("chip", "Peak GPU memory", "peak_used_mib", 1024, "GiB"),
        ("temp", "Peak GPU temperature", "peak_gpu_c", 1, "°C"),
        ("flash", "Peak GPU power", "peak_gpu_w", 1, "W"),
        ("ram", "Min. available RAM", "min_available_ram_mib", 1024, "GiB"),
        ("energy", "Est. GPU energy", "estimated_gpu_wh", 1, "Wh"),
    )
    items = []
    for symbol, label, key, scale, unit in metrics:
        value = telemetry.get(key)
        amount = "—"
        if value is not None:
            if type(value) not in (int, float) or not math.isfinite(value):
                raise ValueError(f"Invalid measurement for {key}")
            amount = f"{value/scale:,.2f}".removesuffix("0") + f" <span>{unit}</span>"
        items.append(f'<div><dt>{icon(symbol)}{label}</dt><dd>{amount}</dd></div>')
    return '<dl class="machine">' + "".join(items) + "</dl>"


def pairs(fields):
    return "".join(f"<div><dt>{text(k)}</dt><dd>{text(v)}</dd></div>" for k, v in fields)


def group(heading, fields):
    return f'<article><h3>{heading}</h3><dl class="facts">{pairs(fields)}</dl></article>'


def details(run, mode):
    card = run["card"]
    elapsed, active, totals = run["elapsed_s"], run["active_s"], run["overall"]
    context = card.get("context")
    model = group("Model settings", [
        ("Model version", card.get("model_version")), ("Reasoning effort", card.get("effort")),
        ("Context", f"{context:,} tokens" if type(context) is int else context),
        ("Drafting mode", card.get("drafting")), ("Loops", card.get("loops")),
        ("Read pictures", card.get("pictures")), ("Strata Desktop", card.get("strata_version")),
        ("Strata engine", card.get("engine_version")),
    ])
    per_solve = elapsed / totals["final"] if elapsed is not None and totals["final"] else None
    r1, r2 = totals["round1_model_s"], totals["round2_model_s"]

    def seconds(value):
        return f"{value:,.1f} s" if value is not None else "—"

    timing = group("Time and requests", [
        ("Elapsed time", seconds(elapsed)), ("Active time", seconds(active)),
        ("Round 1 model time", seconds(r1)), ("Round 2 model time", seconds(r2) if totals["eligible"] else "—"),
        ("Total model time", seconds(r1+r2)), ("First attempts", totals["projects"]),
        ("Retry requests", run["requests"]-totals["projects"]), ("Time per solve", seconds(per_solve)),
    ])
    info = group("Run information", [
        ("Framework", build_label(run)), ("Run date", card.get("date")), ("Sessions", run.get("sessions")),
        ("Requests", run["requests"]), ("Seeds unreported", run.get("seed_unreported")),
        ("Seed mismatches", run.get("seed_mismatch")), ("Device samples", run["telemetry"].get("samples")),
    ])
    ids = [("Run label", run["label"]), ("Model name", card.get("model_name")),
           ("Served model", run.get("model")), ("Protocol", run.get("protocol"))]
    for i, revision in enumerate(run.get("revisions", []), 1):
        ids.extend([(f"Session {i} commit", (revision or {}).get("commit")),
                    (f"Session {i} release SHA-256", (revision or {}).get("release_sha256"))])
    note = "Time per solve divides elapsed time, including any downtime, by the number of final solves."
    if run.get("expand_next"):
        note += " Full marks in " + ", ".join(run["expand_next"]) + ". Add harder projects in the next release."
    return f'''<section id="details" aria-labelledby="rhead">
    <div class="sectionhead"><h2 id="rhead">Run details</h2><span class="source">{icon("info")} {text(mode)}</span></div>
    <div class="panel info">{hardware(run["telemetry"])}
    <div class="session">{model}{timing}{info}</div>
    <div class="ids"><dl>{pairs(ids)}</dl></div>
    <div class="finding">{icon("info")}<p>{text(note)}</p></div></div></section>'''


def render_single(run, mode):
    calls = throughput.requests(run["trials"])
    style = stylesheet("scorecard.css")
    return f'''<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="color-scheme" content="dark">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'">
<title>{text(run["label"])} · {pack_title(run)} · CodingTrials</title>
<style>{style}</style></head>
<body>{masthead(run, mode)}{overview(run)}{speed.overview(calls)}{warning(run)}{domain_table(run)}
{speed.single(calls, run["domains"])}
{project_table(run)}{details(run, mode)}
<footer>{brand()}<a href="#overview">Back to top {icon("up")}</a></footer>
</main></body></html>'''
