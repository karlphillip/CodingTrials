"""Opt-in, uncalibrated engineering challenges. No imports into the frozen packs."""

from dataclasses import dataclass, field
import math
from textwrap import dedent

from engineering.tasks import Issue
from tools.operations import need

from ..core.catalog import DEV, SHARED, TOTAL

DOMAINS = ("cpp", "graphics")
PACK = "challenge-1"


@dataclass
class Challenge(Issue):
    difficulty: str = "Challenge"
    controls: dict = field(default_factory=dict)


def variant(source, *edits):
    """Derive small, reviewable defects. Fail at catalog construction on drift."""
    for before, after in edits:
        need(source.count(before) == 1, "Ambiguous control edit " + before)
        source = source.replace(before, after)
    return source


def project(key, title, spec, inputs, oracle, consumer, reference, alternate, starter,
            faults, *, floating=False, files=None, editable="engine.hpp", kind=Challenge):
    vectors = list(inputs)
    targets = [oracle(row) for row in vectors]
    need(len(vectors) == len(set(map(tuple, vectors))) == TOTAL, key + " needs 28 distinct cases")
    for row in vectors + targets:
        need(isinstance(row, list) and row and all(type(x) in (float, int) and math.isfinite(x)
             and (isinstance(x, float) or abs(x) <= 2**53) for x in row), key + " invalid row")
    need(floating or all(type(x) is int for row in targets for x in row), "Noninteger target")
    base = {"types.hpp": (SHARED / "types.hpp").read_text(),
            "main.cpp": consumer.strip() + "\n" + (SHARED / "main.cpp").read_text(),
            **(files or {}), editable: starter}
    controls = {"alternate": alternate, **faults}
    need(len(controls) == 4 and len({*controls.values(), reference, starter}) == 6,
         key + " duplicate or missing implementations")
    return kind(key, title, "cpp", "C++" if key.startswith("CP") else "Graphics",
                [(v,) for v in vectors], targets, DEV, floating, base, {editable: reference},
                "# " + title + "\n\n" + dedent(spec).strip(),
                controls={name: {editable: body} for name, body in controls.items()})


def suite(smoke=False):
    from domains.cpp import callbacks, callable_box, package, batch
    from domains.graphics import camera, mesh, lighting, joints
    modules = [callbacks, camera] if smoke else [
        callbacks, callable_box, package, batch, camera, mesh, lighting, joints]
    return [mod.build() for mod in modules]
