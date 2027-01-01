"""Challenge 7. Authored workloads with reproducible generated fixtures."""

from copy import deepcopy
from dataclasses import dataclass
from functools import lru_cache
from textwrap import dedent

from tools.operations import need
from .challenge import Challenge
from .pilot import VisionTask
from .core.catalog import SHARED, TOTAL

PACK = "challenge-7"
DOMAINS = {"PY": "Python", "CP": "C++", "CV": "Vision", "CG": "Graphics"}
IDS = frozenset(f"{p}-{n:03}" for p in DOMAINS for n in range(71, 79))
THREADED = tuple(sorted(key for key in IDS if key.startswith("CP-")))


def clean(text):
    return dedent(text).strip() + "\n"


@dataclass
class Workload:
    title: str
    goal: str
    skills: tuple
    contract: str
    locked: dict
    starter: dict
    primary: dict
    alternate: dict
    scale: int
    # Each fault disables one documented policy at the named call site.
    sites: tuple

    def inputs(self, key):
        from bench.tasks import fingerprint

        # Percent of the project limit, in development, core and stress order.
        sizes = (
            8, 15, 24, 33,
            0, 7, 9, 17, 26, 31, 49, 50, 64, 73, 81, 93, 98, 99,
            0, 19, 47, 61, 79, 91, 94, 97, 99, 100,
        )
        for i, size in enumerate(sizes):
            seed = int(fingerprint([key, i, "scene-v1"])[:7], 16)
            flags = 0 if i < 4 else (1 + (i - 5) % 7)
            yield ([seed, max(1, self.scale * size // 100) if size else 0, flags],)

    def build(self, key, expected):
        prefix = key[:2]
        cpp = prefix in ("CP", "CG")
        cases = list(self.inputs(key))
        primary = {k: clean(v) for k, v in self.primary.items()}
        controls = {"alternate": {k: clean(v) for k, v in self.alternate.items()}}
        for bit, (name, site, replacement) in zip((1, 2, 4), self.sites, strict=True):
            need(primary[name].count(site) == 1, f"{key} ambiguous fault {site}")
            controls[f"policy{bit}"] = {**primary, name: primary[name].replace(site, replacement)}
        base = {k: clean(v) for k, v in (self.locked | self.starter).items()}
        need(
            set(primary) == set(self.starter) == set(self.alternate)
            and not set(primary) & set(self.locked),
            key,
        )
        if cpp:
            base["main.cpp"] += (SHARED / "main.cpp").read_text()
            base["types.hpp"] = (SHARED / "types.hpp").read_text()
        else:
            base["main.py"] = (SHARED / "main.py").read_text()
        need(len(cases) == len(expected) == TOTAL, key)
        task = VisionTask if prefix == "CV" else Challenge
        brief = f"""# {self.title}
{self.goal}
Complete the editable components in this existing system. The driver, its input generation
and output checks are fixed. Every input is [seed,n,flags]. Seed is nonnegative, n is
0..{self.scale}, and flags is a bit mask 0..7. The three policies combine independently.
The driver handles n=0. Process cases independently. The batch limit is 10 seconds for
up to 24 inputs and 1536 MiB including the worker. Large cases use the same contract.
All indices are zero-based. The driver records intermediate results as well as final ones.
Preserve the visible API, including input ownership. Treat arithmetic as mathematical
integers except for explicit fixed-width operations and floating point geometry.
"""
        return task(
            key,
            self.title,
            "cpp" if cpp else "py",
            DOMAINS[prefix],
            cases,
            expected,
            4,
            False,
            base,
            primary,
            brief + "\n" + clean(self.contract),
            controls=controls,
        )


def recipes():
    from domains.cpp import services
    from domains.graphics import renderer
    from domains.python import eventlog
    from domains.vision import camera

    for prefix, module in zip(DOMAINS, (eventlog, services, camera, renderer), strict=True):
        for i, job in enumerate(module.jobs(), 71):
            yield f"{prefix}-{i:03}", job


@lru_cache(maxsize=2)
def _suite(smoke):
    from domains.cpp import service_answers
    from domains.graphics import render_answers
    from domains.python import event_answers
    from domains.vision import camera_answers

    answers = (
        service_answers.DATA | render_answers.DATA | event_answers.DATA | camera_answers.DATA
    )
    need(set(answers) == IDS, "Missing Challenge 7 fixtures")
    return [
        job.build(key, answers[key]) for key, job in recipes() if not smoke or key.endswith("071")
    ]


def suite(smoke=False):
    return deepcopy(_suite(smoke))
