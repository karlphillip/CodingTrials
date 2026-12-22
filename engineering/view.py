"""Portable report with an optional paired comparison and no remote resources."""

from html import escape

from bench.tasks import DOMAINS

STYLE = """
*{box-sizing:border-box} body{background:#f1f5f7;color:#17354a;font:15px/1.45 system-ui,sans-serif;margin:0}
main{max-width:1130px;margin:auto;padding:32px 28px} h1{font-size:30px;letter-spacing:-.7px;margin:12px 0}
h2{font-size:19px;margin:0 0 14px} p{margin:8px 0} header{background:#102e45;color:#fff;padding:22px 26px;border-radius:12px}
header small{font-weight:bold;letter-spacing:1.6px;color:#8ce4ce} header p{color:#d6e5ec} section{margin-top:16px;background:white;
border-radius:11px;padding:20px 24px;border:1px solid #d5e0e5;overflow:auto} .sub{color:#4d6676;font-size:13px}
.row{display:flex;align-items:center;justify-content:space-between;gap:12px;flex-wrap:wrap}
.note{background:#edf6f5;padding:12px 15px;border-left:3px solid #00836f;margin-top:12px}
table{width:100%;border-collapse:collapse;font-variant-numeric:tabular-nums} td,th{padding:9px 10px;text-align:right;border-bottom:1px solid #dfe7ea}
td:first-child,th:first-child{text-align:left} th{color:#546d7c;font-size:12px;letter-spacing:.2px;background:#f5f8fa}
tr:last-child td{border-bottom:0} .tag{font-weight:600;font-size:13px} .a{color:#007361} .b{color:#4252ad}
.bad{color:#a3471f} .fixed{color:#007361} .code{font:13px monospace;color:#547183;margin-right:10px}
.track{height:6px;border-radius:4px;background:#ebf0f3;min-width:80px;margin:6px 0 2px}
.track i{display:block;height:100%;border-radius:4px;background:#078475} .b .track i{background:#5261bf}
small{font-size:12px} .strong{font-weight:bold;background:#edf3f6} .model{max-width:460px;overflow-wrap:anywhere}
details{margin-top:16px;overflow-wrap:anywhere} summary{cursor:pointer;font-weight:bold}
@media print{body{background:white}main{padding:0} section,tr{break-inside:avoid} .results{break-inside:auto}}
@media screen and (max-width:650px){main{padding:12px}section{padding:13px}h1{font-size:23px}body{font-size:14px}}
"""


def render(runs, paired=None):
    e = lambda value: escape(str(value), quote=True)
    names = "AB"[: len(runs)]
    m = runs[0][0]
    p = m["protocol"]
    label = "Project debugging" if p["track"] == "projects" else "Function implementation"
    if p["smoke"]:
        label = "Unranked smoke test"
    txt = [
        '<!doctype html><html lang="en"><meta charset="utf-8">',
        '<meta name="viewport" content="width=device-width, initial-scale=1">',
        "<title>Local Engineering Benchmark</title><style>" + STYLE + "</style><main>",
        "<header><small>LOCAL ENGINEERING BENCHMARK &nbsp; / &nbsp; 2.0</small><h1>"
        + label
        + "</h1>",
        f"<p>{len(p['tasks'])} tasks · {p['repeats']} trial(s) per task · {p['max_tokens']:,} tokens per reply · "
        f"Temperature {p['temperature']:g} · "
        + ("One conditional repair" if p["repair"] != "off" else "First answer only")
        + "</p>",
    ]
    for name, (manifest, _, _) in zip(names, runs):
        txt.append(
            f"<p><b>{name}</b> &nbsp; {e(manifest['label'])} · {e(manifest['quantization'])}</p>"
        )
    txt.append("</header>")

    def row(cells, header=False, style=""):
        tag = "th" if header else "td"
        txt.append(
            f'<tr class="{style}">' + "".join(f"<{tag}>{v}</{tag}>" for v in cells) + "</tr>"
        )

    def section(title, headers):
        txt.append("<section><h2>" + title + "</h2><table>")
        row(headers, True)

    def bar(value, name):
        return (
            f'<span class="{name.lower()}"><b>{value:.2f}</b><div class="track">'
            f'<i style="width:{value:.3f}%"></i></div></span>'
        )

    for stage, title in [("direct", "First attempt"), ("assisted", "After the repair policy")]:
        section(
            title,
            ["Domain"]
            + [n + " score / 100" for n in names]
            + (["B − A"] if paired else ["Solved"]),
        )
        stats = [run[2][stage] for run in runs]
        for domain in ["Overall", *DOMAINS]:
            vals = stats if domain == "Overall" else [s["domains"][domain] for s in stats]
            delta = (
                f"{vals[1]['score'] - vals[0]['score']:+.2f} pp"
                if paired
                else f"{vals[0]['solved']} / {vals[0]['attempts']}"
            )
            row(
                [e(domain)] + [bar(v["score"], n) for v, n in zip(vals, names)] + [delta],
                style="strong" if domain == "Overall" else "",
            )
        txt.append("</table>")
        if paired:
            comp = paired[stage]
            ci = comp["bootstrap95_pp"]
            txt.append(
                f'<div class="note">A higher on {len(comp["tasks_A_higher"])} tasks · '
                f"B higher on {len(comp['tasks_B_higher'])} · {comp['tasks_tied']} tied. "
                + (
                    f"Exploratory paired 95% interval for B − A [{ci[0]:+.2f}, {ci[1]:+.2f}] pp."
                    if ci
                    else ""
                )
                + "</div>"
            )
        txt.append("</section>")
    section(
        "Cost and debugging",
        [
            "Run",
            "Requests",
            "Repairs",
            "Accepted",
            "Solved by repair",
            "Request time",
            "Completion tokens",
        ],
    )
    for name, (_, _, stats) in zip(names, runs):
        v = stats["policy"]
        row(
            [
                name,
                v["total_calls"],
                v["attempted"],
                v["accepted"],
                v["fixed"],
                f"{stats['timing']['summed_request_s']:.2f} s",
                f"{v['completion_tokens']:,}" if v["completion_tokens"] is not None else "Unknown",
            ]
        )
    txt.append("</table>")
    for name, (_, _, stats) in zip(names, runs):
        d = stats["assisted"]["diagnostics"]
        timing = stats["timing"]
        if "fail_to_pass_passed" in d:
            txt.append(
                f'<p class="sub">{name} · Resolved {d["fail_to_pass_passed"]}/{d["fail_to_pass_total"]} broken held-out cases '
                f"and retained {d['pass_to_pass_passed']}/{d['pass_to_pass_total']} previously passing cases after the policy.</p>"
            )
        txt.append(
            f'<p class="sub">{name} · {timing["measured_active_s"]:.2f} s measured active time. {timing["note"]}</p>'
        )
    txt.append(
        '</section><section class="results"><div class="row"><h2>Task results</h2>'
        '<label><input id="filter" type="checkbox"> Only show tasks with a missed first attempt</label></div>'
        '<p class="sub">Cells show strict solves / trials. The second column for each run includes carried first answers.</p><table>'
    )
    row(["Issue"] + [f"{n} {s}" for n in names for s in ["first", "after"]], True)
    for task in p["tasks"]:
        key = task["id"]
        items = [f'<span class="code">{e(key)}</span> {e(task["title"])}']
        clean = True
        for _, _, stats in runs:
            for stage in ("direct", "assisted"):
                detail = stats[stage]["per_task"][key]
                ok = detail["solved"] == detail["attempts"]
                clean = clean and ok
                items.append(
                    f'<span class="tag {"fixed" if ok else "bad"}">{detail["solved"]} / {detail["attempts"]}</span>'
                )
        row(items, style="clean" if clean else "")
    txt.append(
        "</table></section><section><h2>Interpretation</h2>"
        "<p>A solve requires all development and held-out checks, in every required build. "
        "Each domain contributes 25%. A repair can replace a failed first answer only if it passes development checks. "
        "The held-out checks have no role in selection.</p>"
        '<p class="sub">Curated tasks provide limited evidence for a general ranking. Request time includes server work and transport.</p>'
        "<details><summary>Run configuration</summary>"
    )
    for n, (manifest, _, _) in zip(names, runs):
        txt.append(
            f"<p><b>{n}</b> · {e(manifest['model'])} · {e(manifest['runtime'])} · {e(manifest['hardware'])}</p>"
        )
    txt.append(
        f'<p class="sub">Protocol {e(m["protocol_id"])}</p></details></section></main>'
        '<script>document.getElementById("filter").onchange=function(){'
        'document.querySelectorAll("tr.clean").forEach(row=>row.hidden=this.checked)};</script></html>'
    )
    return "\n".join(txt)
