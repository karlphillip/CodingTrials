"""Materialize the case partitions and the isolated consumer/implementation trees."""

import ast
import copy
import inspect
import json
import math
from dataclasses import dataclass
from textwrap import dedent, indent

from domains.cpp.boundaries import EXTRA as CPP_CASES
from domains.graphics.boundaries import EXTRA as GRAPHICS_CASES
from domains.python.boundaries import EXTRA as PYTHON_CASES
from domains.vision.boundaries import EXTRA as VISION_CASES
from engineering.tasks import DOMAIN, ROOT, Issue

EXTRA = PYTHON_CASES | CPP_CASES | VISION_CASES | GRAPHICS_CASES

DEV = 4
CORE = 18
TOTAL = 28
LEVELS = {1: "Intermediate", 2: "Advanced", 3: "Expert"}
REGISTRY = {}
SHARED = ROOT / "projects" / "shared"


@dataclass
class Project(Issue):
    difficulty: str = ""

    def prompt(self):
        return (
            "The locked consumer calls solve(a). Implement process(a) in the editable module "
            "and preserve the consumer interface. Each case is independent.\n"
            + super().prompt()
        )


def python_tree(fn, starter, helper):
    # Extract the authored reference only. The prompt sees the starter tree.
    source = dedent(inspect.getsource(fn))
    tree = ast.parse(source).body[-1]
    body = source.splitlines()[tree.lineno:]
    base = {"main.py": (SHARED / "main.py").read_text(),
            "probe.py": "from engine import process\n\ndef solve(a):\n    return process(a)\n"}
    good = {}
    prefix = ""
    if helper:
        rule = tree.body[0]
        if not isinstance(rule, ast.FunctionDef) or rule.name != "rule":
            raise ValueError(fn.__name__)
        good["policy.py"] = dedent("\n".join(body[:rule.end_lineno - tree.lineno])) + "\n"
        body = body[rule.end_lineno - tree.lineno:]
        base["policy.py"] = helper.strip() + "\n"
        prefix = "from policy import rule\n\n"
    prefix += "def process(a):\n"
    good["engine.py"] = prefix + "\n".join(body) + "\n"
    base["engine.py"] = prefix + indent(dedent(starter).strip(), "    ") + "\n"
    return base, good


def cpp_tree(starter, solution, helper):
    base = {"main.cpp": '#include "engine.hpp"\nRow solve(const Row& a) { return process(a); }\n'
            + (SHARED / "main.cpp").read_text(), "types.hpp": (SHARED / "types.hpp").read_text()}
    good = {}
    prefix = '#pragma once\n#include "types.hpp"\n'
    if helper:
        base["policy.hpp"], good["policy.hpp"] = [prefix + h.strip() + "\n" for h in helper]
        prefix += '#include "policy.hpp"\n'
    base["engine.hpp"] = prefix + dedent(starter).strip() + "\n"
    good["engine.hpp"] = prefix + dedent(solution).strip() + "\n"
    return base, good


def project(key, level, title, spec, inputs, anchor, starter, *, cpp=None, helper=None, real=False):
    """Four development, fourteen regular withheld and ten stress cases in that order."""
    def register(oracle):
        if key in REGISTRY:
            raise ValueError("Duplicate project " + key)
        # Match the actual Python wire types (e.g. nested lists, never tuples).
        regular = list(inputs)
        p, q, edge, limit = EXTRA[key]
        ordered = regular[:16] + [p, q] + regular[16:] + [edge, limit]
        vectors = json.loads(json.dumps(ordered, allow_nan=False))
        if len(vectors) != TOTAL or len({json.dumps(x) for x in vectors}) != TOTAL:
            raise ValueError(key + " needs 28 distinct arguments")
        if cpp and not all(isinstance(v, list) and all(type(x) in (float, int)
                           and math.isfinite(x) and abs(x) <= 2**53 for x in v) for v in vectors):
            raise ValueError(key + " expected a flat numeric C++ vector")
        expected = [oracle(copy.deepcopy(v)) for v in vectors]
        if expected[0] != anchor:
            raise ValueError(f"{key} independent anchor differs: {anchor} versus {expected[0]}")
        for row in expected:
            if not isinstance(row, list) or not all(type(x) in (int, float) and math.isfinite(x)
                    and (real or (type(x) is int and (not cpp or abs(x) <= 2**53))) for x in row):
                raise ValueError(f"{key} invalid target {row!r}")
        base, good = (cpp_tree(starter, cpp, helper) if cpp
                      else python_tree(oracle, starter, helper))
        statement = "# " + title + "\n\n" + dedent(spec).strip()
        REGISTRY[key] = Project(key, title, "cpp" if cpp else "py", DOMAIN[key[:2]],
                                [(v,) for v in vectors], expected, DEV, real,
                                base, good, statement, difficulty=LEVELS[level])
        return oracle
    return register


def suite(smoke=False):
    # Import the four core modules once to populate the decorator registry.
    import domains.cpp.core
    import domains.graphics.core
    import domains.python.core
    import domains.vision.core
    projects = [REGISTRY[k] for k in sorted(REGISTRY)]
    for prefix in DOMAIN:
        group = [t for t in projects if t.id.startswith(prefix)]
        if len(group) != 16 or {t.difficulty for t in group} != set(LEVELS.values()):
            raise ValueError("Incomplete domain " + prefix)
    if smoke:
        return [t for t in projects if t.id in {"py35", "cp33", "cv36", "cg39"}]
    return projects


def cpp_project(key, level, title, spec, inputs, anchor, old, new, *, headers="", helper=None, real=False):
    """The C++ consumer includes the module as one translation unit, with no build-system edits."""
    def module(body):
        includes = "".join(f"#include <{h}>\n" for h in headers.split())
        return (includes + "inline Row process(const Row& a) {\n"
                + indent(dedent(body).strip(), "    ") + "\n}\n")
    return project(key, level, title, spec, inputs, anchor, module(old), cpp=module(new),
                   helper=helper, real=real)
