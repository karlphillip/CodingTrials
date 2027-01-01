"""Challenge 9 calibration. Variable workloads with interacting policy masks."""

from copy import deepcopy
from functools import lru_cache

from engineering.evaluate import match
from tools.operations import need

from . import catalog
from .challenge import Challenge
from .pilot import VisionTask
from .systems import DOMAINS

PACK = catalog.STRESS
IDS = frozenset(f"{p}-{n:03}" for p in DOMAINS for n in range(91, 95))
THREADED = tuple(sorted(k for k in IDS if k.startswith("CP-")))


def recipes():
    from domains.cpp import progress
    from domains.graphics import visibility
    from domains.python import dynamic
    from domains.vision import motion

    for prefix, module in zip(
        DOMAINS, (dynamic, progress, motion, visibility), strict=True
    ):
        for i, job in enumerate(module.jobs(), 91):
            yield f"{prefix}-{i:03}", job


class Diagnostics:
    def stage(self, i, j):
        if self.id.startswith("CV"):
            frames = self.cases[i][0][1]
            if j == 0:
                return "frame count"
            if j <= frames * self.width:
                frame, feature = divmod(j - 1, self.width)
                return f"measurement frame {frame}, feature {feature}"
            return "path, cost or multiplicity"
        if self.id.startswith("CP"):
            return ("service trace", "optimal partition")[j // 3]
        if self.id.startswith("CG"):
            return ("visibility", "temporal reconstruction", "exposure")[j // 2]
        return ("decoded stream", "engine", "prefix audit")[j // 3]

    def explain(self, builds, public_lines):
        for mode, build in builds.items():
            if build["status"] != "wrong_answer":
                continue
            i = build["failed"][0]
            need(0 <= i < self.dev, "Expected a development case")
            words = public_lines[mode][i].split()[1:]
            if words == ["-1"]:
                label = "Driver validation failed. Check stage shapes, required calls and progress."
            else:
                label = "Check the number and order of output values."
                for j, (word, want) in enumerate(zip(words, self.expected[i])):
                    if not match(self, "1 " + word, [want]):
                        label = (
                            f"First mismatch in {self.stage(i,j)} at output index {j}."
                        )
                        break
            build["diagnostic"] = (label + "\n" + build["diagnostic"])[:1800]


class Project(Diagnostics, Challenge):
    pass


class Video(Diagnostics, VisionTask):
    @property
    def width(self):
        # The locked driver flattens a fixed number of measurements per frame.
        from domains.vision.motion import WIDTHS

        return WIDTHS[self.id]


@lru_cache(maxsize=1)
def _suite():
    from domains.cpp import progress_answers
    from domains.graphics import visibility_answers
    from domains.python import dynamic_answers
    from domains.vision import motion_answers

    expected = (
        progress_answers.DATA
        | visibility_answers.DATA
        | dynamic_answers.DATA
        | motion_answers.DATA
    )
    need(expected.keys() == IDS, "Missing Challenge 9 fixtures")
    items = []
    for key, job in recipes():
        cls = Video if key.startswith("CV") else Project
        items.append(cls(**vars(job.build(key, expected[key]))))
    return items


def suite(smoke=False):
    return deepcopy([t for t in _suite() if not smoke or t.id.endswith("091")])
