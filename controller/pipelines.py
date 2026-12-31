"""Challenge 6. Build independent, three-stage repair and implementation projects."""

import inspect
from dataclasses import dataclass
from typing import Callable
from functools import lru_cache
from copy import deepcopy
from textwrap import dedent, indent

from bench.tasks import fingerprint
from tools.operations import need
from .challenge import Challenge
from .core.catalog import SHARED, DEV, TOTAL
from .pilot import VisionTask

PACK = "challenge-6"
DOMAINS = {"PY": "Python", "CP": "C++", "CV": "Vision", "CG": "Graphics"}
IDS = frozenset(f"{p}-{n:03}" for p in DOMAINS for n in range(61, 69))
THREADED = tuple(sorted(k for k in IDS if k.startswith("CP-")))


@dataclass(frozen=True)
class Stage:
    skill: str
    contract: str
    oracle: Callable
    alternate: Callable | None = None
    cpp: tuple = ()

    def source(self, name, cpp, version):
        # The three mutants each drop a documented optional mode in a different stage.
        if cpp:
            body = self.cpp[int(version == "alternate")].strip()
            if "FUNCTION" not in body:
                raise ValueError(self.skill)
            if version == "legacy":
                need(body.count("bool mode") == 1, "Ambiguous mode parameter")
                head, impl = body.split("bool mode", 1)
                args, code = impl.split("{", 1)
                body = head + "bool mode" + args + "{\n    mode = false;" + code
            return '#pragma once\n#include "pipeline.hpp"\n' + body.replace("FUNCTION", name) + "\n"
        fn = self.alternate if version == "alternate" else self.oracle
        src = inspect.getsource(fn).replace("def " + fn.__name__ + "(", "def " + name + "(", 1)
        if version == "legacy":
            first, rest = src.split("\n", 1)
            src = first + "\n    mode = False\n" + rest
        return src


def grid_stage(name, spec, oracle, primary, alternate):
    header = """inline Grid FUNCTION(const Grid& x, bool mode) {
    using namespace std;
    Grid out = x;
    int h = x.size(), w = h ? x[0].size() : 0;
"""
    bodies = tuple(
        header + indent(s.strip(), "    ") + "\n    return out;\n}" for s in (primary, alternate)
    )
    return Stage(name, spec, oracle, cpp=bodies)


INTERFACE = """
#pragma once
#include <algorithm>
#include <array>
#include <bit>
#include <cmath>
#include <cstdint>
#include <deque>
#include <functional>
#include <limits>
#include <map>
#include <numeric>
#include <queue>
#include <set>
#include <tuple>
#include <utility>
#include <vector>
using Vec = std::vector<int>;
using Grid = std::vector<Vec>;
"""

DRIVER = """
#include "decode.hpp"
#include "pipeline.hpp"
#include "plan.hpp"
#include "resolve.hpp"
Row solve(const Row &r) {
    int h = r[0], w = r[1];
    Grid x(h, Vec(w));
    for (int i = 0; i < h * w; i++)
        x[i / w][i % w] = r[5 + i];
    Row result;
    auto append = [&](const Grid &g) {
        if (int(g.size()) != h)
            return false;
        for (auto &line : g) {
            if (int(line.size()) != w)
                return false;
            result.insert(result.end(), line.begin(), line.end());
        }
        return true;
    };
    // INBOX
    const auto a = decode(x, r[2]);
    if (!append(a))
        return Row{-1};
    const auto b = resolve(a, r[3]);
    if (!append(b))
        return Row{-1};
    const auto c = plan(b, r[4]);
    result.insert(result.end(), c.begin(), c.end());
    return result;
}
"""

PROBE = """from decode import decode
from resolve import resolve
from plan import plan

def solve(r):
    h, w, a, b, c = r[:5]
    x = [r[i:i+w] for i in range(5,len(r),w)]
    out = []
    for fn, flag in ((decode,a),(resolve,b)):
        backup = [line[:] for line in x]
        result = fn(x, bool(flag))
        if backup != x:
            return [-1]
        x = result
        if len(x)!=h or any(len(row)!=w for row in x):
            return [-1]
        out.extend(v for row in x for v in row)
    backup = [line[:] for line in x]
    answer = plan(x, bool(c))
    return out + answer if x == backup else [-1]
"""

FORMAT = """Restore the pipeline. The read-only driver records BOTH intermediate grids
in row-major order, then appends the plan. Implement all stages, preserving the public API.
Input [H,W,A,B,C, ...H*W values in row-major order]. H=0..18, W=3..10.
Values are integers 0..15. All indices start at zero. A, B and C are independent
Boolean flags passed as mode to decode, resolve and plan respectively. Each
grid operation returns a new H by W grid and must not mutate its input. Use
mathematical floor and nonnegative residues for positive moduli. For H=0
each grid is empty and plan returns [0,1]. For nonempty grids optimize exactly.
Counts of optimal solutions are reduced modulo 1000000007. The worker allows
10 seconds per graded batch of up to 24 inputs, with 1536 MiB including the
worker. Process all inputs independently. Handle empty grids explicitly."""


def cases(key):
    # A local integer generator makes the inputs independent of Python's random module.
    state = int(fingerprint(key)[:8], 16)

    def draw():
        nonlocal state
        state = (state * 1664525 + 1013904223) % (1 << 32)
        return state >> 28

    shapes = [
        (2, 3),
        (3, 4),
        (1, 5),
        (5, 5),
        (0, 4),
        (1, 3),
        (4, 5),
        (5, 6),
        (6, 7),
        (7, 8),
        (8, 5),
        (6, 4),
        (5, 9),
        (8, 8),
        (9, 6),
        (7, 4),
        (10, 7),
        (6, 10),
        (0, 9),
        (1, 10),
        (11, 3),
        (9, 9),
        (12, 4),
        (4, 10),
        (10, 9),
        (13, 8),
        (16, 7),
        (18, 10),
    ]
    for i, (h, w) in enumerate(shapes):
        flags = 0 if i < DEV else [1, 2, 4, 3, 5, 6, 7][(i - 5) % 7]
        values = [draw() for _ in range(h * w)]
        if key == "PY-062" and i == 3:
            # A noncentral cut beats the legacy midpoint heuristic. Keep the
            # original draws above so later cases retain the same inputs.
            values = [1] * (h * w)
        if i == 10:
            values = [0] * (h * w)
        if i == 15:
            values = [15] * (h * w)
        if i in (12, 19, 23):
            values = [(i + j // w + j % w) % 2 * 15 for j in range(h * w)]
        if i in (17, 24):
            values = values[:w] * h
        yield [h, w, flags & 1, (flags >> 1) & 1, flags >> 2, *values]


def expected(row, stages, threaded):
    h, w, a, b, c = row[:5]
    x = [row[i : i + w] for i in range(5, len(row), w)]
    result = []
    if threaded:
        # The first publication contains version zero only.
        result.extend((v + 1) % 16 for v in row[5:])
        result.extend(row[5:])
    for stage, flag in zip(stages[:2], (a, b)):
        x = stage.oracle(deepcopy(x), bool(flag)) if h else []
        need(len(x) == h and all(len(line) == w for line in x), stage.skill)
        need(all(type(v) is int and 0 <= v <= 15 for line in x for v in line), stage.skill)
        result.extend(v for line in x for v in line)
    answer = stages[2].oracle(x, bool(c)) if h else [0, 1]
    need(
        len(answer) == 2 and all(type(v) is int and 0 <= v < 2**31 for v in answer), stages[2].skill
    )
    return result + answer


REPAIRS = frozenset(key for key in IDS if key.endswith(("062", "065")))


def repair_starter(stages, cpp):
    from domains.python import coding
    from domains.cpp import legacy_pipeline as legacy_cpp
    from domains.python import legacy_pipeline as legacy_py

    idx = coding.PLANS.index(stages[-1])
    if cpp:
        return (
            '#pragma once\n#include "pipeline.hpp"\n'
            "inline Vec plan(const Grid& x, bool mode) {\n    if(x.empty()) return {0,1};\n"
            + indent(legacy_cpp.STARTERS[idx], "    ")
            + "\n}\n"
        )
    fn = legacy_py.STARTERS[idx]
    return inspect.getsource(fn).replace("def " + fn.__name__ + "(", "def plan(", 1)


def project(key, title, stages):
    from domains.cpp import publication

    prefix = key[:2]
    cpp = prefix in ("CP", "CG")
    threaded = prefix == "CP"
    suffix = ".hpp" if cpp else ".py"
    names = ["decode", "resolve", "plan"]

    def sources(variant):
        result = {}
        for name, stage in zip(names, stages):
            flavor = "legacy" if name == variant else variant
            result[name + suffix] = stage.source(name, cpp, flavor)
        if threaded:
            result["inbox.hpp"] = (
                publication.ALTERNATE if variant == "alternate" else publication.PRIMARY
            )
        return result

    starter = {}
    for name in names:
        if cpp:
            sig = "Vec" if name == "plan" else "Grid"
            ret = "Vec{0,1}" if name == "plan" else "x"
            starter[name + suffix] = (
                '#pragma once\n#include "pipeline.hpp"\n'
                + f"inline {sig} {name}(const Grid& x, bool mode) {{ return {ret}; }}\n"
            )
        else:
            ret = "[0, 1]" if name == "plan" else "[row[:] for row in x]"
            starter[name + suffix] = f"def {name}(x, mode):\n    return {ret}\n"
    if cpp:
        driver = DRIVER
        if threaded:
            driver = driver.replace("    // INBOX", publication.PROBE)
            driver = '#include "inbox.hpp"\n' + driver
            starter["inbox.hpp"] = publication.START
        locked = {
            "main.cpp": '#include "types.hpp"\n' + driver + (SHARED / "main.cpp").read_text(),
            "types.hpp": (SHARED / "types.hpp").read_text(),
            "pipeline.hpp": INTERFACE,
        }
    else:
        locked = {"main.py": (SHARED / "main.py").read_text(), "probe.py": PROBE}
    if key in REPAIRS:
        for name, stage in zip(names[:2], stages):
            starter[name + suffix] = stage.source(name, cpp, "legacy")
        starter["plan" + suffix] = repair_starter(stages, cpp)
    rows = list(cases(key))
    answers = [expected(row, stages, threaded) for row in rows]
    need(len(rows) == len(set(map(tuple, rows))) == TOTAL, key + " invalid case inventory")
    text = ["# " + title, FORMAT]
    if not cpp:
        text.append(
            "Use list[list[int]] for both grids and list[int] for the plan. Return Python integers."
        )
    if key in REPAIRS:
        text.append(
            "The existing transforms predate the optional policies. Repair them and replace the approximate planner. All contracts below are authoritative."
        )
    if threaded:
        text.append(publication.SPEC)
    for name, stage in zip(names, stages):
        text.append(name + suffix + " — " + stage.skill + "\n" + dedent(stage.contract).strip())
    controls = {v: sources(v) for v in ("alternate", *names)}
    cls = VisionTask if prefix == "CV" else Challenge
    return cls(
        key,
        title,
        "cpp" if cpp else "py",
        DOMAINS[prefix],
        [(r,) for r in rows],
        answers,
        DEV,
        False,
        locked | starter,
        sources("primary"),
        "\n\n".join(text),
        controls=controls,
    )


def recipes():
    from domains.cpp import scheduling
    from domains.graphics import rendering
    from domains.vision import imaging
    from domains.python import streaming, coding

    for prefix, module in zip(DOMAINS, (streaming, scheduling, imaging, rendering)):
        for i, (name, front, back, plan) in enumerate(module.PROJECTS, 61):
            yield f"{prefix}-{i:03}", name, (front, back, coding.PLANS[plan])


@lru_cache(maxsize=2)
def _suite(smoke):
    return [
        project(k, title, stages)
        for k, title, stages in recipes()
        if not smoke or k.endswith("061")
    ]


def suite(smoke=False):
    return deepcopy(_suite(smoke))


class Revised:
    """The driver owns its dependencies. Keep the 6.0 builder intact for replay."""

    PACK = "challenge-6.1"
    IDS = IDS
    THREADED = THREADED

    @staticmethod
    def suite(smoke=False):
        items = suite(smoke)
        for t in items:
            if t.id not in THREADED:
                continue
            t.base["main.cpp"] = '#include <thread>\n#include <memory>\n' + t.base["main.cpp"]
            # Exercise the driver without a transitive include in either solution.
            for files in (t.base, t.correct, *t.controls.values()):
                files["inbox.hpp"] = files["inbox.hpp"].replace("#include <thread>\n", "")
        return items
