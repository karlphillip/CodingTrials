"""Portable, script-free two-round scorecards. Only public summaries are rendered."""
from html import escape
from string import ascii_uppercase


STYLE = """
*{box-sizing:border-box}body{background:#f4f6fa;color:#17233a;margin:0;
font:15px/1.5 system-ui,sans-serif;font-variant-numeric:tabular-nums}
main{max-width:1230px;padding:4vw;margin:auto}h1{font-size:clamp(28px,4vw,48px);
letter-spacing:-.04em;margin:8px 0}h2{font-size:21px;margin:32px 0 10px}
h3{margin:0 0 18px;font-size:17px}p,small,dt,footer{color:#485872}
.tag{color:#254ac0;font-weight:700;letter-spacing:.1em;text-transform:uppercase}
.cards{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(290px,100%),1fr));gap:16px}
article,.table{background:white;border:1px solid #dfe5ed;border-radius:12px;overflow:auto}
article{padding:21px;overflow-wrap:anywhere}b{color:#2045a9}strong{font-size:30px}
.bar{display:flex;height:10px;background:#e6ebf4;border-radius:3px;overflow:hidden;margin:12px 0}
i{background:#3051c4}i+i{background:#12806e}summary{cursor:pointer;color:#274595;font-weight:600}
dl{display:grid;grid-template-columns:1fr 1.4fr;gap:6px}dd{margin:0}
table{width:100%;border-collapse:collapse;white-space:nowrap}th,td{text-align:right;
padding:10px 16px;border-bottom:1px solid #e4e9f1}th{font-size:13px;color:#42516d}
th:first-child,td:first-child{text-align:left}tbody tr:hover{background:#f3f7ff}
footer{overflow-wrap:anywhere;margin-top:22px;font-size:13px}.good{color:#096853}.bad{color:#a53823}
@media print{body{background:white;font-size:10pt}article,tr{break-inside:avoid}main{padding:0}}
"""


def card(letter, run):
    c = run["overall"]
    total = c["projects"]
    recovery = f'{c["recovered"]}/{c["eligible"]}' if c["eligible"] else "none needed"
    fields = dict(run["card"], served_id=run["model"], sessions=run["sessions"],
                  requests=run["requests"], seed_unreported=run["seed_unreported"],
                  seed_mismatch=run["seed_mismatch"])
    for k in ("peak_gpu_c", "peak_gpu_w", "peak_used_mib", "min_available_ram_mib", "estimated_gpu_wh"):
        fields[k] = run["telemetry"][k]
    meta = "".join(f'<dt>{k.replace("_"," ").capitalize()}</dt><dd>{escape(str(v)) if v is not None else "—"}</dd>'
                   for k,v in fields.items())
    return f"""<article><h3><b>{letter}</b> · {escape(run['label'])}</h3>
    <strong>{c['final']}/{total}</strong> final · {c['final']/total:.1%}
    <div class="bar"><i style="width:{100*c['round1']/total}%"></i>
    <i style="width:{100*c['recovered']/total}%"></i></div>
    <b>{c['round1']}/{total} budgeted</b> · {recovery} recovered
    <p>{run['elapsed_s']:.1f} s elapsed · {run['active_s']:.1f} s active
    <br>Model time · R1 {c['round1_model_s']:.1f} s · R2 {c['round2_model_s']:.1f} s</p>
    {"<p>Interrupted run. Timing and energy span multiple sessions.</p>" if run["interrupted"] else ""}
    <details><summary>Model and measurements</summary><dl>{meta}</dl></details></article>"""


def table(headers, body):
    head = "".join(f"<th scope=col>{escape(h)}</th>" for h in headers)
    return f'<div class="table"><table><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table></div>'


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
    cards = "".join(card(letter, r) for letter, r in runs)
    domains = ""
    for name in first["domains"]:
        for letter, r in runs:
            g = r["domains"][name]
            recovered = f'{g["recovered"]}/{g["eligible"]}' if g["eligible"] else "—"
            domains += (f'<tr><th>{escape(name)} · {letter}</th><td>{g["round1"]}/{g["projects"]}</td>'
                        f'<td>{recovered}</td><td>{g["final"]}/{g["projects"]}</td>'
                        f'<td>{g["round1_s"]:.1f}</td><td>{g["round2_s"]:.1f}</td></tr>')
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
            projects += (f'<td class="{style}">{final}</td><td>{row["round1_s"]:.2f}</td>'
                         f'<td>{second}</td><td>{len(row["requests"])-1}</td>')
        projects += "</tr>"
    heads = ["Project"] + [a+" "+h for a,_ in runs for h in ("result","R1 s","R2 s","retries")]
    return f"""<!doctype html><html lang="en"><meta charset="utf-8">
    <meta name="viewport" content="width=device-width,initial-scale=1">
    <meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'">
    <title>CodingTrials · Challenge 4</title><style>{STYLE}</style><main>
    <div class="tag">CodingTrials / Challenge 4 · {mode}</div><h1>Two-round results</h1>
    <p>Blue shows first submissions solved within 16,384 tokens. Green adds failures
    recovered in a shared 360-second window per project. Final counts include both.</p>
    <div class="cards">{cards}</div><h2>Domain results</h2>
    {table(["Domain / model","Budgeted","Recovered / eligible","Final","Round 1 s","Round 2 s"], domains)}
    <p>{escape(note)}</p>{contrasts(data)}<h2>Project timing</h2>
    <p>Times include grading. A dash means no second round. The last on-time submission
    can finish grading after the deadline. Elapsed time includes downtime across sessions.</p>
    {table(heads, projects)}<footer>Matched protocol {escape(first['protocol'])}</footer></main></html>"""
