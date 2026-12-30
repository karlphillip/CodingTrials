"""Linked, script-free views of request throughput for the two-round benchmark."""
import math
import statistics

from .report_parts import DOMAINS, icon, text
from .throughput import rounds, summarize


COLORS = dict(zip(DOMAINS.values(), ("#56f4c1", "#bba8ff", "#62caff", "#ffab7b")))
CAPTION = ("Rates divide completion tokens by the corresponding model request seconds, including "
           "prompt processing and API overhead. Grading time is excluded. "
           "* Partial coverage excludes requests without a token count or a positive duration.")
LEGACY = "Per-request throughput unavailable in this CSV. Export the verified run folder to recover it."


def heading(recovery):
    switch = ""
    if recovery:
        switch = '''<fieldset class="vx-switch"><legend>Throughput stage</legend>
        <label><input id="vx-first" type="radio" name="vx" checked><span>Round 1</span></label>
        <label><input id="vx-retry" type="radio" name="vx"><span>Recovery</span></label></fieldset>'''
    return f'<div class="sectionhead"><h2>Generation throughput</h2>{switch}</div>'


def overview(calls):
    if not calls:
        return ""
    first, recovery = rounds(calls)

    def item(label, value, detail, color):
        return (f'<div><span>{label}</span><b style="color:var(--{color})">{value}</b>'
                f'<small>{detail}</small></div>')

    def metric(label, group, color):
        detail = f"tok/s · {group.measured}/{group.count}" if group.count else "No retries"
        return item(label, group.display, detail, color)

    accepted = "—" if first.acceptance is None else f"{first.acceptance:.1f}%"
    coverage = f"{first.drafts}/{first.count}" if first.drafts < first.count else ""
    return f'''<a href="#speed" class="vx-band">
    {metric("Round 1", first, "mint")}{metric("Recovery", recovery, "iris")}
    {item("R1 drafts accepted", accepted, coverage, "ink")}
    <div class="vx-link">Explore throughput {icon("enter")}</div></a>'''


def project_speed(group):
    if not group.count:
        return ""
    label = f"{group.display} tok/s" if group.measured else "No rate"
    if 0 < group.measured < group.count:
        label = f"Partial · {group.measured}/{group.count}"
    return f'<span class="vel">{label}</span>'


def ticks(values, *, percent=False):
    """Four even intervals with room for identical values and endpoints."""
    low, high = min(values), max(values)
    target = max(high - low, high * .1, .1) / 4
    unit = 10 ** math.floor(math.log10(target))
    for factor in (1, 2, 2.5, 5, 10, 20):
        step = factor * unit
        if step < target:
            continue
        start = math.floor(low / step) * step
        if start + 4 * step < high:
            start = math.floor(low / unit) * unit
        if start + 4 * step >= high:
            break
    if percent:
        start = min(start, 100 - 4 * step)
    return [start + i * step for i in range(5)]


def position(n, scale):
    return 100 * (n - scale[0]) / (scale[-1] - scale[0])


def tip(c):
    value = f"{c.label} · {c.rate:.1f} tok/s"
    if c.acceptance is not None:
        value += f" · {c.acceptance:.1f}% accepted"
    return text(value)


def domain_row(name, calls, axis, avg):
    summary = summarize(calls)
    good = sorted((c for c in calls if c.rate is not None), key=lambda c: c.rate)
    dots, placed = [], []
    if good:
        left, right = position(good[0].rate, axis), position(good[-1].rate, axis)
        dots.append(f'<span class="vx-line" style="left:{left:.4f}%;width:{right-left:.4f}%"></span>')
    for c in good:
        x = position(c.rate, axis)
        # Stack neighboring dots so each link remains usable when speeds are similar.
        y = min((50, 25, 75, 5, 95), key=lambda level: sum(abs(px-x) < 7 and py == level for px, py in placed))
        placed.append((x, y))
        dots.append(f'<a href="#{text(c.project)}" class="vx-dot" style="left:{x:.4f}%;top:{y}%" '
                    f'title="{tip(c)}" aria-label="{tip(c)}"></a>')
    count = f"{len(good)}/{len(calls)} calls" if calls else "No retries"
    return f'''<div class="vx-drow" style="--clr:{COLORS[name]}">
    <div><strong><i></i>{name}</strong><small>{count}</small></div>
    <div class="vx-plot"><span class="vx-mean" style="left:{position(avg,axis):.4f}%"></span>
    {"".join(dots)}</div><b>{summary.display}</b></div>'''


def insight(groups, summary):
    if summary.measured < summary.count:
        missing = [c for calls in groups.values() for c in calls if c.rate is None]
        if len(missing) == 1:
            call = missing[0]
            return f"<b>* Partial coverage.</b> {text(call.label)} ({call.seconds:.2f} s) had no usable rate."
        return f"<b>* Partial coverage.</b> {len(missing)} requests had no usable rate."
    if any(c.retry for calls in groups.values() for c in calls):
        return "Only first-round misses enter recovery. Each dot represents one retry."
    ranges = []
    for name, calls in groups.items():
        if len(calls) >= 2:
            low = min(calls, key=lambda c: c.rate)
            high = max(calls, key=lambda c: c.rate)
            ranges.append((high.rate - low.rate, name, low, high))
    if not ranges or max(ranges)[0] == 0:
        return "The domain rate uses the total request time across its projects."
    gap, name, low, high = max(ranges)
    diff = f", a {100 * gap / low.rate:.1f}% difference" if low.rate else ""
    return (f"<b>{name} had the widest spread.</b> {text(high.project)} ran at {high.rate:.1f} tok/s "
            f"and {text(low.project)} at {low.rate:.1f} tok/s{diff}.")


def scatter(calls, axis):
    paired = [c for c in calls if c.rate is not None and c.acceptance is not None]
    if not paired:
        return ('<div class="vx-empty">No paired measurements. Draft acceptance needs a reported '
                'offer count above zero and an accepted count.</div>')
    xaxis = ticks([c.acceptance for c in paired], percent=True)

    def xp(n):
        return 42 + position(n, xaxis) * 3.9

    def yp(n):
        return 208 - position(n, axis) * 1.85

    marks = []
    for v in axis:
        y = yp(v)
        marks.append(f'<path class="vg" d="M42 {y}H432"/><text x="35" y="{y+4}" text-anchor="end">{v:g}</text>')
    for v in xaxis:
        x = xp(v)
        marks.append(f'<path class="vg" d="M{x} 23V208"/><text x="{x}" y="229" text-anchor="middle">{v:g}%</text>')
    top = max(paired, key=lambda c: c.rate)
    bottom = min(paired, key=lambda c: c.rate)
    for c in paired:
        x, y = xp(c.acceptance), yp(c.rate)
        marks.append(f'<a href="#{text(c.project)}" aria-label="{tip(c)}"><title>{tip(c)}</title>'
                     f'<circle cx="{x}" cy="{y}" r="5.6" stroke="#092931" stroke-width="1.2" '
                     f'fill="{COLORS[c.domain]}" fill-opacity=".92"/></a>')
    if yp(bottom.rate) - yp(top.rate) > 18:
        for c in (top, bottom):
            x, y = xp(c.acceptance), yp(c.rate)
            marks.append(f'<text class="vi" x="{x-9 if x > 237 else x+9}" y="{y+5}" '
                         f'text-anchor="{"end" if x > 237 else "start"}">{text(c.project)}</text>')
    relation = "Correlation needs at least three paired requests and variation in both measurements."
    if len(paired) >= 3:
        try:
            r = statistics.correlation([c.acceptance for c in paired], [c.rate for c in paired])
            relation = f"<b>Pearson r = {r:.2f}.</b> This association does not establish causation."
        except statistics.StatisticsError:
            pass
    return f'''<p>Vertical axis in completion tok/s · {len(paired)} paired requests</p>
    <svg class="vx-scatter" viewBox="0 0 456 258" role="group" aria-label="Speed by draft acceptance, colored by domain">
    {"".join(marks)}<text x="234" y="252" text-anchor="middle">Draft tokens accepted</text></svg>
    <div class="vx-foot">{icon("info")}<p>{relation}</p></div>'''


def request_table(calls, summary):
    rows = []
    for c in sorted(calls, key=lambda c: (c.project, c.retry)):
        prompt = f"{c.prompt:,}" if c.prompt is not None else "—"
        tokens = f"{c.tokens:,}" if c.tokens is not None else "—"
        rate = f"{c.rate:.1f}" if c.rate is not None else "—"
        acceptance = f"{c.acceptance:.1f}%" if c.acceptance is not None else "—"
        drafts = f"{c.accepted:,} / {c.offered:,}" if c.offered is not None else "—"
        rows.append(f'''<tr><th scope="row"><a href="#{text(c.project)}">{text(c.label)}</a></th>
        <td>{text(c.status.replace("_"," ").capitalize())}</td><td>{prompt}</td><td>{tokens}</td>
        <td>{c.seconds:.2f}</td><td>{drafts}</td><td>{acceptance}</td><td><b>{rate}</b></td></tr>''')
    return f'''<details class="panel vx-raw"><summary>Request details
    <span>{summary.measured} of {summary.count} measured</span></summary>
    <div><table><thead><tr><th>Project</th><th>Result</th><th>Input tokens</th><th>Output tokens</th>
    <th>Request s</th><th>Accepted / offered</th><th>Acceptance</th><th>Tok/s</th></tr></thead>
    <tbody>{"".join(rows)}</tbody></table></div></details>'''


def plots(phase, calls, names):
    summary = summarize(calls)
    charts = '<p class="note">No requests in this round have both token counts and positive duration.</p>'
    if summary.measured:
        axis = ticks([c.rate for c in calls if c.rate is not None])
        labels = "".join(f'<span style="left:{i*25}%">{v:g}</span>' for i, v in enumerate(axis))
        groups = {name: [c for c in calls if c.domain == name] for name in DOMAINS.values() if name in names}
        rows = "".join(domain_row(n, values, axis, summary.rate) for n, values in groups.items())
        charts = f'''<div class="vx-plots"><div class="panel vx-box"><h3>Speed by domain</h3>
        <p>Each dot links to a project. The dashed line marks {summary.display} tok/s.</p>
        <div class="vx-drow vx-ticks"><span>Domain</span><div>{labels}</div><span>Tok/s</span></div>{rows}
        <div class="vx-foot">{icon("focus")}<p>{insight(groups,summary)}</p></div></div>
        <div class="panel vx-box"><h3>Draft acceptance and speed</h3>{scatter(calls,axis)}</div></div>'''
    return f'<div class="vx-part vx-{phase}">{charts}{request_table(calls,summary)}</div>'


def single(calls, names):
    if not calls:
        return f'<section id="speed">{heading(False)}<p class="note">{LEGACY}</p></section>'
    first = plots("first", [c for c in calls if not c.retry], names)
    retries = [c for c in calls if c.retry]
    second = plots("retry", retries, names) if retries else ""
    return (f'<section id="speed">{heading(bool(retries))}{first}{second}'
            f'<p class="vx-caption">{CAPTION}</p></section>')
