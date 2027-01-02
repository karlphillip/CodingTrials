"""Presentation helpers for portable HTML reports. SVGs need no external assets."""
from html import escape
import math
from pathlib import Path
import re


DOMAINS = {"PY": "Python", "CP": "C++", "CV": "Vision", "CG": "Graphics"}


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


ICONS = {
    'enter': '<path d="M6 6h12v12M6 18 18 6"/>',
    'up': '<path d="M12 20V4m-7 7 7-7 7 7"/>',
    'first': '<path d="m5 12 4.5 4.5L19 7"/>',
    'recovery': '<path d="M4.6 9A7.8 7.8 0 1 1 5 16M4 3.3v6.2h6.2"/>',
    'miss': '<path d="M6 6l12 12M6 18 18 6"/>',
    'date': '<rect x="3" y="5" width="18" height="16" rx="3"/><path d="M3 10h18M7 3v4m10-4v4"/>',
    'run': '<circle cx="12" cy="13.5" r="8"/><path d="M10 2h4M12 2v3m6.1 2.4 1.8-1.8M12 13.5l3-4"/>',
    'box': '<path d="m12 2 9 5v10l-9 5-9-5V7zM3 7l9 5 9-5M12 12v10m-4.5-17.5 9 5"/>',
    'effort': '<path d="M4 20v-4h3v4H4Zm7 0V10h3v10h-3Zm7 0V4h3v16h-3Z"/>',
    'ctx': '<path d="m8 4H4v16h4m8-16h4v16h-4M7.5 12h.2m4.2 0h.2m4.2 0h.2"/>',
    'flash': '<path d="M14 2 4 14h7l-1 8 10-12h-7z"/>',
    'loops': '<path d="M3.3 10C4 7 6.1 6 8.5 6H21l-4-4M20.7 14c-.7 3-2.8 4-5.2 4H3l4 4"/>',
    'chip': '<rect x="5" y="5" width="14" height="14" rx="2"/><path d="M9 2v3m6-3v3m-6 14v3m6-3v3M2 9h3m-3 6h3m14-6h3m-3 6h3M9 9h6v6H9z"/>',
    'ram': '<rect x="2" y="6" width="20" height="11" rx="2"/><path d="M2 14h20M6 10v1m4-1v1m4-1v1m4-1v1M6 17v2m4-2v2m4-2v2m4-2v2"/>',
    'energy': '<path d="M9 3v6m6-6v6M5 9h14m-12 0v3a5 5 0 0 0 10 0V9m-5 8v4"/>',
    'temp': '<path d="M9 12.7V5a3 3 0 1 1 6 0v7.7a5 5 0 1 1-6 0Zm3-3v7M18 5h2m-2 4h2"/><circle cx="12" cy="17" r="1.1"/>',
    'Graphics': '<path d="m12 2 9 5v10l-9 5-9-5V7zM3 7l9 5 9-5M12 12v10M3 17l9-15 9 15H3Z"/>',
    'Python': '<path d="M12 8H5C1 8 1 17 5 17h2v-2a3 3 0 0 1 3-3h4a3 3 0 0 0 3-3V5c0-4-10-4-10 0v3M12 16h7c4 0 4-9 0-9h-2m0 9v3c0 4-10 4-10 0v-3M10 5h.3m3.4 14h.3"/>',
    'C++': '<path d="M7.1 7 2 12l5.1 5M17 7l5 5-5 5m-3-13-4 16"/>',
    'Vision': '<path d="M2 12s3.7-7 10-7 10 7 10 7-3.7 7-10 7S2 12 2 12Z"/><circle cx="12" cy="12" r="3.3"/>',
    'info': '<circle cx="12" cy="12" r="9"/><path d="M12 11v5m0-9v.3"/>',
    'focus': '<path d="M9 4H4v5m11-5h5v5M4 15v5h5m6 0h5v-5"/><circle cx="12" cy="12" r="3"/>',
}


def icon(name):
    return ('<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-linecap="round" '
            f'stroke-linejoin="round" class="i" aria-hidden="true" focusable="false">{ICONS[name]}</svg>')


def brand():
    return '<span class="logo"><svg viewBox="0 0 36 20" fill="currentColor" aria-hidden="true"><path d="M10 0H16L6 20H0ZM20 0H26L16 20H10ZM30 0H36L26 20H20Z"/></svg>CodingTrials</span>'


def mesh():
    """Decorative wireframe in the masthead, separate from the data charts."""
    strands, steps = 39, 96

    def point(u, v):
        x = u * 850 + v * 60
        y = 112 + v * 69 + 19 * math.sin((u * 2.7 + v * .32) * math.pi)
        y -= (90 - 24 * v) * math.exp(-((u - .43 + .19 * v) / .111) ** 2)
        y -= (48 + 78 * v) * math.exp(-((u - .79 + .206 * v) / .135) ** 2)
        y += (39 - 75 * v) * math.exp(-((u - .89 - .06 * v) / .088) ** 2)
        return x, y

    def path(points):
        return "M" + " ".join(f"{x:.1f},{y:.1f}" for x, y in points)

    def row(j):
        return path(point(i / steps, j / strands) for i in range(-4, steps + 2))

    def col(i):
        return path(point(i / steps, j / 16) for j in range(17))

    parts = ['''<svg class="landscape" viewBox="0 0 850 216" preserveAspectRatio="none" fill="none" aria-hidden="true" focusable="false">
    <defs>
    <linearGradient id="tint" x1="0%" y1="0" x2="100%" y2="0">
        <stop stop-color="#47ddb3" stop-opacity=".05"/>
        <stop offset=".29" stop-color="#59ffd2"/>
        <stop offset=".48" stop-color="#4beec7"/>
        <stop offset=".67" stop-color="#66dced"/>
        <stop offset=".81" stop-color="#ab9dff"/>
        <stop offset="1" stop-color="#918cfb" stop-opacity=".12"/></linearGradient>
    <linearGradient id="hide" x1="0" y1="0" x2="0" y2="1">
        <stop stop-color="white"/>
        <stop offset=".58" stop-color="white"/>
        <stop offset="1" stop-color="black"/></linearGradient>
    <mask id="trim"><rect width="850" height="216" fill="url(#hide)"/></mask>
    <pattern id="coord" width="21" height="21" patternUnits="userSpaceOnUse"><circle cx="1" cy="1" r=".92" fill="#9adbd2" opacity=".34"/></pattern>
    <g id="plus" stroke="#adfdea" stroke-width="1"><path d="M-3.5 0h7M0 -3.5v7"/></g>
    <filter id="soft" x="-20%" y="-50%" width="140%" height="200%"><feGaussianBlur stdDeviation="3"/></filter>
    </defs><g mask="url(#trim)"><path fill="url(#coord)" d="M0 0h850v216H0z"/>''']
    for x, y, a in [(211,64,.55),(358,22,.86),(463,106,.55),(526,43,.77),(715,43,.65),(778,127,.56),(295,106,.4),(631,169,.5)]:
        parts.append(f'<use href="#plus" x="{x}" y="{y}" opacity="{a}"/>')
    parts += ['<g stroke="url(#tint)" stroke-width="0.82">']
    for j in range(strands + 1):
        alpha = .38 + .39 * math.cos(j / strands * 2 * math.pi) ** 2
        if j in (0, strands):
            alpha = 1
            parts.append(f'<path d="{row(j)}" opacity=".6" stroke-width="3" filter="url(#soft)"/>')
        parts.append(f'<path d="{row(j)}" opacity="{alpha:.2f}"/>')
    parts.append('</g>')
    for i in range(steps + 1):
        a = .37 * math.sin(math.pi * (i + 1) / (steps + 4)) ** .45
        color = '#6bf7d1' if i < 53 else ('#80dcfa' if i < 68 else '#c1afff')
        parts.append(f'<path d="{col(i)}" stroke="{color}" stroke-width=".66" opacity="{a:.2f}"/>')
    for i, j in [(28,0),(35,15),(49,10),(57,29),(61,6),(72,28),(84,29),(67,38),(77,3),(90,13),(25,23)]:
        x, y = point(i / steps, j / strands)
        color = '#82ffda' if i<57 else '#c5c6ff'
        parts.append(f'<g fill="{color}"><circle cx="{x:.2f}" cy="{y:.2f}" r="4" filter="url(#soft)"/>'
                     f'<circle cx="{x:.2f}" cy="{y:.2f}" r="1.8"/></g>')
    return ''.join(parts) + '</g></svg>'


def stylesheet(name):
    return "".join(Path(__file__).with_name(k).read_text(encoding="utf-8")
                   for k in ("report_base.css", name, "throughput.css"))


OUTCOMES = {"first": "Budgeted", "recovery": "Recovered", "miss": "Unsolved"}


def text(value):
    return escape(str(value)) if value is not None else "—"


def outcome(row):
    if row["direct"]["solved"]:
        return "first"
    return "recovery" if row["assisted"]["solved"] else "miss"


def project_time(row):
    return row["round1_s"] + (row["round2_s"] or 0)


def model_title(run):
    """Accent a size suffix in a served ID. Keep the exact supplied name in the details."""
    card = run["card"]
    name = str(card.get("model_name") or run.get("model") or run["label"])
    version = str(card.get("model_version") or "")
    if name == run.get("model") and version and name.lower().endswith("-" + version.lower()):
        name = name[:-len(version)-1]
        if name.lower().endswith("-gsq-rco"):
            name = name[:-8]
            version = "GSQ-RCO " + version
    match = re.fullmatch(r"(.+?)[ -](\d+(?:\.\d+)?b(?:-a\d+(?:\.\d+)?b)?)", name, re.I)
    if not match:
        return text(name or run['label']), version
    family, size = match.groups()
    title = family[:1].upper() + family[1:] if name.islower() else family
    return f"{text(title)} <span>{text(size.upper())}</span>", version


def dial(counts, primary=False):
    total, solved = counts["projects"], counts["final"]
    scores = (["first"] * counts["round1"] + ["recovery"] * counts["recovered"]
              + ["miss"] * (total - solved))

    def point(angle, radius):
        radians = math.radians(angle)
        return f"{150 + radius*math.sin(radians):.3f} {150 - radius*math.cos(radians):.3f}"

    ticks = []
    for i in range(120):
        major = i % 5 == 0
        path = f"M {point(i*3, 137.5)} L {point(i*3, 144 if major else 140)}"
        ticks.append(f'<path d="{path}" opacity="{.85 if major else .44}"/>')
    paths = []
    step = 360 / total
    gap = min(1.15, step / 8)
    for i, style in enumerate(scores):
        start, end = i*step + gap, (i+1)*step - gap
        large = int(end - start > 180)
        arc = (f"M {point(start,133)} A 133 133 0 {large} 1 {point(end,133)} "
               f"L {point(end,114)} A 114 114 0 {large} 0 {point(start,114)}Z")
        paths.append(f'<path class="{style}" d="{arc}"/>')
    label = "Round 1" if primary else "Final score"
    if primary:
        solved = counts["round1"]
    score = percent(solved, total)
    return f'''<div class="dial">
    <svg viewBox="0 0 300 300" fill="none" aria-hidden="true">
    <g stroke="#86c7c4" stroke-width="1">{"".join(ticks)}</g>
    <circle cx="150" cy="150" r="103" stroke="#326059" opacity=".8"/>
    <g fill="currentColor" stroke="currentColor" stroke-linejoin="round" stroke-width="2">
    {"".join(paths)}</g></svg>
    <div class="face" role="group" aria-label="{label} {solved}/{total} ({score})">
    <span class="over">{label}</span><strong>{score[:-1]}<span>%</span></strong>
    <span class="dialcount"><b>{solved}</b> of {total} solved</span></div></div>'''


def pack_title(run):
    return {"challenge-9-pilot-r2.1": "Challenge 9 pilot revision 2.1",
            "challenge-9-pilot-r2": "Challenge 9 pilot revision 2",
            "challenge-9-pilot": "Challenge 9 pilot",
            "challenge-8.1": "Challenge 8.1", "challenge-8": "Challenge 8", "challenge-8-pilot": "Challenge 8 pilot",
            "challenge-7": "Challenge 7", "challenge-6.1": "Challenge 6.1", "challenge-6": "Challenge 6", "challenge-5-pilot": "Challenge 5 pilot", "challenge-5": "Challenge 5",
            "challenge-5-calibration": "Challenge 5 calibration"}.get(run.get("pack"), "Challenge 4")
