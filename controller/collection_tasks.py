"""Builders shared only by the full Challenge 5 collection."""

from math import isfinite
from textwrap import dedent

from bench.tasks import fingerprint
from tools.operations import need
from .challenge import Challenge, variant
from .core.catalog import SHARED, DEV, TOTAL
from .pilot import VisionTask

PACK = "challenge-5"
IDS = frozenset(f"{prefix}-{k:03}" for prefix in ("CP", "CG", "PY", "CV") for k in range(53, 61))
THREADED = ("CP-053", "CP-055", "CP-056", "CP-057")


def suite(smoke=False):
    from domains.cpp import frames, splice, stealing, spsc, listeners, storage, views, resource_path
    from domains.python import fanout, dictionary, quantiles, roster, joins, shared_jobs, sheet, patch
    from domains.vision import (
        crossings,
        tiles,
        homography,
        shutter,
        stereo_join,
        pose,
        panorama,
        trajectories,
    )
    from domains.graphics import hierarchy, skin, clipping, hiz, schedule, history, media, barriers

    groups = (
        (fanout, dictionary, quantiles, roster, joins, shared_jobs, sheet, patch),
        (frames, splice, stealing, spsc, listeners, storage, views, resource_path),
        (crossings, tiles, homography, shutter, stereo_join, pose, panorama, trajectories),
        (hierarchy, skin, clipping, hiz, schedule, history, media, barriers),
    )
    return [mod.build() for group in groups for mod in (group[:1] if smoke else group)]


class Calibration:
    """Fixed unranked subset. Shares the exact projects and grading rules."""

    PACK = "challenge-5-calibration"
    IDS = ("PY-053", "PY-058", "CP-053", "CP-055", "CV-053", "CV-057", "CG-053", "CG-057")

    @classmethod
    def suite(cls, smoke=False):
        return [t for t in suite(smoke) if t.id in cls.IDS]


def problem(
    key,
    title,
    spec,
    rows,
    oracle,
    probe,
    reference,
    alternate,
    starter,
    edits,
    *,
    floating=False,
    files=None
):
    """Only trusted per-domain modules construct packets. Oracles stay on the host."""
    prefix = key[:2]
    domain = {"CP": "C++", "PY": "Python", "CV": "Vision", "CG": "Graphics"}[prefix]
    cpp = prefix in ("CP", "CG")
    inputs = list(rows)
    targets = [oracle(r.copy()) for r in inputs]
    need(len(inputs) == len(set(map(tuple, inputs))) == TOTAL, key + " needs 28 distinct cases")
    for row in inputs + targets:
        need(
            type(row) is list
            and row
            and all(type(x) in (int, float) and isfinite(x) and abs(x) <= 2**53 for x in row),
            "Invalid vector " + key,
        )
    need(floating or all(type(x) is int for row in targets for x in row), key + " needs integer targets")
    name = "engine.hpp" if cpp else "engine.py"
    if cpp:
        locked = {
            "types.hpp": (SHARED / "types.hpp").read_text(),
            "main.cpp": '#include "types.hpp"\n'
            + probe.strip()
            + "\n"
            + (SHARED / "main.cpp").read_text(),
        }
    else:
        locked = {"main.py": (SHARED / "main.py").read_text(), "probe.py": probe.strip() + "\n"}
    locked.update(files or {})

    def src(body):
        return {name: dedent(body).strip() + "\n"}

    controls = {"alternate": src(alternate)}
    for label, change in edits.items():
        controls[label] = src(variant(reference, change))
    versions = [src(reference), src(starter), *controls.values()]
    need(len(versions) == len(set(map(fingerprint, versions))) == 6, key + " needs six distinct controls")
    cls = VisionTask if prefix == "CV" else Challenge
    return cls(
        key,
        title,
        "cpp" if cpp else "py",
        domain,
        [(r,) for r in inputs],
        targets,
        DEV,
        floating,
        locked | src(starter),
        src(reference),
        "# " + title + "\n\n" + dedent(spec).strip(),
        controls=controls,
        difficulty="Expert" if int(key[-3:]) < 55 else "Challenge",
    )


def graphics(key, title, spec, rows, oracle, primary, other, start, edits, *, floating=False):
    includes = """#pragma once
#include "types.hpp"
#include <algorithm>
#include <array>
#include <cmath>
#include <limits>
#include <tuple>
#include <map>
#include <utility>
"""

    def body(code):
        return includes + "inline Row render(const Row& r){\n" + code + "\n}\n"

    return problem(
        key,
        title,
        "Implement Row render(const Row& r).\n" + spec,
        rows,
        oracle,
        '#include "engine.hpp"\nRow solve(const Row& r){return render(r);}',
        body(primary),
        body(other),
        body(start),
        edits,
        floating=floating,
    )


def python(
    key,
    title,
    spec,
    rows,
    oracle,
    primary,
    other,
    start,
    edits,
    probe="from engine import solve",
    *,
    floating=False
):
    return problem(key, title, spec, rows, oracle, probe, primary, other, start, edits, floating=floating)
