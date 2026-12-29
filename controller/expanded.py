"""Challenge 2. Four equally weighted domains, independently verified controls."""

from math import isfinite
from textwrap import dedent

from bench.tasks import fingerprint
from tools.operations import need

from .core.catalog import DEV, SHARED, TOTAL
from .challenge import Challenge

PACK = "challenge-2"
DOMAINS = ("python", "cpp", "vision", "graphics")


def fixture(key, title, spec, cases, oracle, locked, reference, alternate, starter, faults):
    lang = "cpp" if key.startswith("CP") else "py"
    domain = {"CP": "C++", "PY": "Python", "CV": "Vision"}[key[:2]]
    vectors = list(cases)
    targets = [oracle(row.copy()) for row in vectors]
    need(len(vectors) == len(set(map(tuple, vectors))) == TOTAL, key + " needs 28 distinct cases")
    for row in vectors + targets:
        need(type(row) is list and row and all(type(x) is int and isfinite(x) and abs(x) <= 2**53
                                             for x in row), "Invalid integer vector " + key)
    controls = {"alternate": alternate, **faults}
    versions = [reference, starter, *controls.values()]
    need(len(controls) == 4 and len(set(map(fingerprint, versions))) == 6 and
         all(set(v) == set(reference) for v in versions) and not locked.keys() & reference.keys(),
         "Check control variants and editable paths for " + key)
    return Challenge(key, title, lang, domain, [(row,) for row in vectors], targets, DEV, False,
                     locked | starter, reference, "# " + title + "\n\n" + dedent(spec).strip(),
                     controls=controls)


def python_project(key, title, spec, cases, oracle, reference, alternate, starter, faults):
    locked = {"main.py": (SHARED / "main.py").read_text(),
              "probe.py": "from engine import process\n\ndef solve(a):\n    return process(a)\n"}

    def files(src):
        return {"engine.py": dedent(src).strip() + "\n"}

    return fixture(key, title, spec, cases, oracle, locked, files(reference), files(alternate),
                   files(starter), {name: files(src) for name, src in faults.items()})


def cpp_project(key, title, spec, cases, oracle, api, reference, alternate, starter, faults):
    # The locked probe exercises a public policy API independently of the state machine.
    locked = {"types.hpp": (SHARED / "types.hpp").read_text(),
              "api.hpp": '#pragma once\n#include <cstddef>\n#include "types.hpp"\n' + api,
              "main.cpp": '#include "api.hpp"\n' + """
Row solve(const Row& input) {
    Row out = probe(input);
    Row result = replay(input);
    out.insert(out.end(), result.begin(), result.end());
    return out;
}
""" + (SHARED / "main.cpp").read_text(),
              "CMakeLists.txt": """cmake_minimum_required(VERSION 3.20)
project(telemetry LANGUAGES CXX)
add_library(policy STATIC policy.cpp)
target_compile_features(policy PUBLIC cxx_std_20)
add_executable(probe main.cpp engine.cpp)
target_link_libraries(probe PRIVATE policy)
"""}

    def files(pair):
        return {name: '#include "api.hpp"\n' + dedent(body).strip() + "\n"
                for name, body in zip(("policy.cpp", "engine.cpp"), pair, strict=True)}

    return fixture(key, title, spec, cases, oracle, locked, files(reference), files(alternate),
                   files(starter), {name: files(pair) for name, pair in faults.items()})


def suite(smoke=False):
    from domains.graphics import camera, joints, lighting, mesh
    from domains.cpp import allocator, journal, routing, telemetry
    from domains.python import streams
    from domains.vision import tracking

    groups = (streams.TASKS, (telemetry.build, allocator.build, routing.build, journal.build),
              tracking.TASKS, (camera.build, mesh.build, lighting.build, joints.build))
    return [build() for tasks in groups for build in (tasks[:1] if smoke else tasks)]
