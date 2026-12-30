"""Portable, script-free two-round scorecards. Only public summaries are rendered."""
from html import escape
from string import ascii_uppercase


STYLE = """
*{box-sizing:border-box}body{background:#f4f6fa;color:#17233a;margin:0;
font:15px/1.5 system-ui,sans-serif;font-variant-numeric:tabular-nums}
main{max-width:1230px;padding:4vw;margin:auto}h1{font-size:clamp(28px,4vw,48px);
letter-spacing:-.04em;margin:8px 0}h2{font-size:21px;margin:32px 0 10px}
h3{margin:0 0 16px;font-size:17px}p,small,dt,footer{color:#485872}
.tag{color:#254ac0;font-weight:700;letter-spacing:.1em;text-transform:uppercase}
.cards{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(290px,100%),1fr));gap:16px}
article,.table{background:white;border:1px solid #dfe5ed;border-radius:12px;overflow:auto}
article{padding:21px;overflow-wrap:anywhere;container-type:inline-size}b{color:#2045a9}
.metrics{display:grid;grid-template-columns:1.35fr 1fr 1fr;gap:14px}
.metrics div{display:grid;align-content:space-between;gap:4px}
.metrics span{font-size:13px;font-weight:600;color:#485872}
.metrics strong{font-size:26px;line-height:1.2;letter-spacing:-.03em}
.metrics .score{font-size:34px}
.bar{display:flex;height:11px;background:#e6ebf4;border-radius:4px;overflow:hidden;margin:18px 0 12px}
.budgeted{background:#3051c4}.recovered{background:#12806e}
.stage{display:flex;flex-wrap:wrap;align-items:baseline;justify-content:space-between;gap:0 12px;margin:6px 0}
.stage i{display:inline-block;width:10px;height:10px;border-radius:2px;margin-right:8px}
.stage span,.timing{color:#485872;font-size:14px}
.timing{margin:12px 0;border-top:1px solid #e4e9f1;padding-top:12px;text-wrap:balance}
summary{cursor:pointer;color:#274595;font-weight:600}
@container (max-width:620px){
.metrics{grid-template-columns:1fr 1fr}.metrics div:first-child{grid-column:1/-1}
.metrics strong{font-size:20px}.metrics .score{font-size:30px}}
@container (max-width:400px){.stage{display:grid;gap:1px}.stage span{margin-left:18px}}
@container (max-width:270px){.timing{font-size:13px}}
@container (max-width:240px){.metrics{grid-template-columns:1fr}}
dl{display:grid;grid-template-columns:1fr 1.4fr;gap:6px}dd{margin:0}
table{width:100%;border-collapse:collapse;white-space:nowrap}th,td{text-align:right;
padding:10px 16px;border-bottom:1px solid #e4e9f1}th{font-size:13px;color:#42516d}
th:first-child,td:first-child{text-align:left}tbody tr:hover{background:#f3f7ff}
.domains .final{font-weight:700}
@media(max-width:850px){.domains th,.domains td{padding:9px 7px;font-size:13px}
.domains thead th{white-space:normal;line-height:1.2}}
@media(max-width:580px){
.tag{font-size:12px;letter-spacing:.06em}
.domains table,.domains tbody{display:block}
.domains thead{position:absolute;clip-path:inset(100%);width:1px;height:1px;overflow:hidden}
.domains tr{display:grid;grid-template-columns:1fr 1fr;padding:12px 16px;gap:8px;
border-bottom:1px solid #e4e9f1}
.domains td,.domains th{border:0;padding:0;text-align:left;white-space:normal}
.domains .final{grid-column:2;grid-row:1;text-align:right}
.domains .final::before{content:"Final ";font-weight:400;color:#485872}
.domains td[data-label]::before{display:block;content:attr(data-label);font-size:12px;color:#485872}}
footer{overflow-wrap:anywhere;margin-top:22px;font-size:13px}.good{color:#096853}.bad{color:#a53823}
@media print{body{background:white;font-size:10pt}article,tr{break-inside:avoid}main{padding:0}}
"""


def build_label(run):
    version = run.get("framework_version", "unknown")
    commits = []
    for rev in run.get("revisions", []):
        commit = (rev or {}).get("commit")
        label = str(commit)[:12] if commit else "unknown"
        if commit and rev.get("dirty") is True:
            label += " (modified)"
        elif commit and rev.get("dirty") is None:
            label += " (working tree unknown)"
        if label not in commits:
            commits.append(label)
    suffix = ", ".join(commits) if commits else "not recorded"
    return f"CodingTrials {version} · Git {suffix}"


def percent(count, total):
    return f"{100 * count / total:.1f}".removesuffix(".0") + "%"


def duration(seconds):
    if seconds < 59.95:
        return f"{seconds:.1f} s"
    minutes, seconds = divmod(round(seconds), 60)
    hours, minutes = divmod(minutes, 60)
    prefix = f"{hours}h {minutes:02}m" if hours else f"{minutes}m"
    return f"{prefix} {seconds:02}s"


def card(letter, run):
    c = run["overall"]
    total = c["projects"]
    final = c["final"]
    recovery = (f'{c["recovered"]}/{c["eligible"]} recovered ({percent(c["recovered"], c["eligible"])})'
                if c["eligible"] else "No recovery needed")
    elapsed = run["elapsed_s"]
    per_solve = f"{elapsed / final:.1f} s" if final and elapsed is not None else "—"
    if elapsed is None:
        timing = f'{c["round1_s"] + c["round2_s"]:.1f} s summed project time · wall clock unavailable'
    else:
        timing = f'{elapsed:.1f} s elapsed · {run["active_s"]:.1f} s active'
    second = f'{c["round2_model_s"]:.1f} s' if c["eligible"] else "—"
    fields = dict(run["card"], served_id=run.get("model"), sessions=run.get("sessions"),
                  requests=run["requests"], seed_unreported=run.get("seed_unreported"),
                  seed_mismatch=run.get("seed_mismatch"))
    for i, rev in enumerate(run.get("revisions", []), 1):
        fields[f"session_{i}_commit"] = (rev or {}).get("commit")
        fields[f"session_{i}_release_sha256"] = (rev or {}).get("release_sha256")
    for k in ("peak_gpu_c", "peak_gpu_w", "peak_used_mib", "min_available_ram_mib", "estimated_gpu_wh"):
        fields[k] = run["telemetry"].get(k)
    meta = "".join(f'<dt>{escape(k.replace("_"," ").capitalize())}</dt><dd>{escape(str(v)) if v is not None else "—"}</dd>'
                   for k,v in fields.items())
    return f"""<article><h3><b>{letter}</b> · {escape(str(run['label']))}</h3>
    <div class="metrics">
    <div><span>Final score</span><strong class="score">{final}/{total} ({percent(final, total)})</strong></div>
    <div><span>Total run time</span><strong>{duration(elapsed) if elapsed is not None else '—'}</strong></div>
    <div><span>Time per solve</span><strong>{per_solve}</strong></div></div>
    <div class="bar" aria-hidden="true"><i class="budgeted" style="width:{100*c['round1']/total}%"></i>
    <i class="recovered" style="width:{100*c['recovered']/total}%"></i></div>
    <div class="stage"><b><i class="budgeted"></i>{c['round1']}/{total} budgeted ({percent(c['round1'], total)})</b>
    <span>Round 1 model time · {c['round1_model_s']:.1f} s</span></div>
    <div class="stage"><b><i class="recovered"></i>{recovery}</b>
    <span>Round 2 model time · {second}</span></div>
    <p class="timing">{timing} · {run['requests']} requests</p>
    {"<p>Interrupted run. Timing and energy span multiple sessions.</p>" if run["interrupted"] else ""}
    <small>{escape(build_label(run))}</small>
    <details><summary>Model and measurements</summary><dl>{meta}</dl></details></article>"""


def table(headers, body, *, css=""):
    head = "".join(f"<th scope=col>{escape(h)}</th>" for h in headers)
    classes = f"table {css}" if css else "table"
    return f'<div class="{classes}"><table><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table></div>'


def contrasts(data):
    if "paired" not in data:
        return ""
    rows = ""
    for stage, name in (("direct", "Budgeted"), ("assisted", "Final")):
        for pair in data["paired"]["stages"][stage]["pairs"]:
            a, b = ascii_uppercase[pair["a"]], ascii_uppercase[pair["b"]]
            result = pair["overall"]
            low, high = result["interval95_pp"]
            label = " · effort" if [pair["a"], pair["b"]] in data["effort_pairs"] else ""
            rows += (f'<tr><th>{b} − {a} · {name}{label}</th><td>{result["delta_pp"]:+.1f}</td>'
                     f'<td>[{low:+.1f}, {high:+.1f}]</td>'
                     f'<td>{result["wins"]} / {result["ties"]} / {result["losses"]}</td></tr>')
    return ("<h2>Matched differences</h2><p>Positive values favor the first letter shown. "
            "Intervals resample whole projects within domains. One run per model cannot measure "
            "variation across fresh generations.</p>" +
            table(["Pair", "Gap (pp)", "Exploratory 95% interval", "Wins / ties / losses"], rows))


def render(data):
    runs = list(zip(ascii_uppercase, data["runs"]))
    first = runs[0][1]
    mode = "Official" if first["ranked"] else "Unranked smoke" if first["smoke"] else "Unranked subset"
    if data.get("csv"):
        mode = "CSV preview · evidence unverified"
    cards = "".join(card(letter, r) for letter, r in runs)
    domains = ""
    for name in first["domains"]:
        for letter, r in runs:
            g = r["domains"][name]
            recovered = f'{g["recovered"]}/{g["eligible"]}' if g["eligible"] else "—"
            domains += (f'<tr><th scope="row">{escape(name)} · {letter}</th>'
                        f'<td data-label="Budgeted">{g["round1"]}/{g["projects"]}</td>'
                        f'<td data-label="Recovered / eligible">{recovered}</td>'
                        f'<td class="final">{g["final"]}/{g["projects"]} ({percent(g["final"], g["projects"])})</td>'
                        f'<td data-label="Round 1 s">{g["round1_s"]:.1f}</td>'
                        f'<td data-label="Round 2 s">{g["round2_s"]:.1f}</td></tr>')
    ready = sorted({d for _, r in runs for d in r["expand_next"]})
    note = ("Full marks in at least one run. Increase count and difficulty next release for "
            + ", ".join(ready) + ".") if ready else ""
    projects = ""
    for i, t in enumerate(first["trials"]):
        projects += f'<tr><th>{escape(t["id"])}</th>'
        for _, r in runs:
            row = r["trials"][i]
            timed = row["round2_s"]
            style = "good" if row["assisted"]["solved"] else "bad"
            final = "budgeted" if row["direct"]["solved"] else "recovered" if style == "good" else "miss"
            second = "—" if timed is None else f"{timed:.2f}"
            retries = row["retries"] if "retries" in row else len(row["requests"])-1
            projects += (f'<td class="{style}">{final}</td><td>{row["round1_s"]:.2f}</td>'
                         f'<td>{second}</td><td>{retries}</td>')
        projects += "</tr>"
    heads = ["Project"] + [a+" "+h for a,_ in runs for h in ("result","R1 s","R2 s","retries")]
    return f"""<!doctype html><html lang="en"><meta charset="utf-8">
    <meta name="viewport" content="width=device-width,initial-scale=1">
    <meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'">
    <title>CodingTrials · Challenge 4</title><style>{STYLE}</style><main>
    <div class="tag">CodingTrials / Challenge 4 · {mode}</div><h1>Two-round results</h1>
    <p>Each project gets one 16,384-token attempt. Only failures get a 360-second recovery window.</p>
    <div class="cards">{cards}</div><h2>Domain results</h2>
    {table(["Domain / model","Budgeted","Recovered / eligible","Final","Round 1 s","Round 2 s"], domains, css="domains")}
    <p>{escape(note)}</p>{contrasts(data)}<h2>Project timing</h2>
    <p>Times include grading. A dash means no second round. The last on-time submission
    can finish grading after the deadline. Total run time includes downtime across sessions.
    Time per solve divides total run time by final solves.</p>
    {table(heads, projects)}<footer>Protocol {escape(str(first['protocol'] or 'not recorded'))}</footer></main></html>"""
