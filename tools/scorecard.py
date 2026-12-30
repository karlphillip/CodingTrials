"""Dark, self-contained Challenge 4 reports for the controller and portable CSVs."""

from .comparison_report import render_comparison
from .report_parts import build_label, duration, percent
from .single_report import render_single


def render(data):
    runs = data["runs"]
    first = runs[0]
    mode = "Official" if first["ranked"] else "Unranked smoke" if first["smoke"] else "Unranked subset"
    if data.get("csv"):
        mode = "CSV preview · evidence unverified"
    if len(runs) == 1:
        return render_single(first, mode)
    return render_comparison(data, mode)
