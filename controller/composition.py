"""Ranked multi-stage projects. Pilot inputs and solutions remain separate."""

import re
from copy import deepcopy
from functools import lru_cache

from engineering.evaluate import match
from tools.operations import need

from .challenge import Challenge
from .pilot import VisionTask
from .systems import DOMAINS

PACK = "challenge-8"
IDS = frozenset(f"{p}-{n:03}" for p in DOMAINS for n in range(83, 91))
THREADED = tuple(sorted(k for k in IDS if k.startswith("CP-")))


def recipes():
    from domains.cpp import coordination
    from domains.graphics import optics
    from domains.python import planning
    from domains.vision import sequences

    for prefix, module in zip(
        DOMAINS, (planning, coordination, sequences, optics), strict=True
    ):
        for i, job in enumerate(module.jobs(), 83):
            yield f"{prefix}-{i:03}", job


class Observed:
    def prompt(self):
        # Keep full arrays for development diagnostics without spending the
        # context window on the serialized example frames.
        out = super().prompt()
        for row in self.expected[:2]:
            if len(row) > 22:
                out = out.replace(
                    " -> " + str(row) + "\n",
                    " -> " + str(row[:12])[:-1] + ", ... , " + str(row[-8:])[1:] + "\n",
                    1,
                )
        return out.replace(
            "Consumer examples (required behavior)",
            "Consumer examples (long arrays abbreviated with ...). The first two integers "
            "are the lengths of the intermediate and final arrays.",
            1,
        )

    def _coordinate(self, stage, index, case, width):
        if self.id.startswith("CG"):
            frame, pixel = divmod(index, 120)
            y, x = divmod(pixel, 12)
            return f"{stage} frame {frame}, pixel (x={x}, y={y})"
        if self.id.startswith("CV"):
            if stage == "intermediate":
                frame, feature = divmod(index, width // case[1])
                return f"measurement frame {frame}, feature {feature}"
            return (
                ("minimum cost", "optimal sequence count")[index]
                if index < 2
                else f"action at frame {index - 2}"
            )
        if self.id.startswith("PY") and stage == "intermediate":
            r, c = divmod(index, 7)
            return f"decoded row {r}, column {c}"
        return f"{stage} scalar {index}"

    def explain(self, builds, public_lines):
        """Refine the public judge's truncated diagnostic. Never read hidden rows."""
        for mode, build in builds.items():
            if build["status"] != "wrong_answer":
                continue
            i = build["failed"][0]
            need(0 <= i < self.dev, "Expected a development case")
            expected = self.expected[i]
            words = public_lines[mode][i].split()[1:]
            if words == ["-1"]:
                build["diagnostic"] = (
                    "The locked driver returned -1. Check its validation conditions "
                    "before comparing numeric values.\n" + build["diagnostic"]
                )[:1800]
                continue
            # Even if output has the wrong length, report a bad stage size.
            for j, (token, value) in enumerate(zip(words, expected)):
                if not match(self, "1 " + token, [value]):
                    if j < 2:
                        label = ("intermediate length", "final length")[j]
                    elif j < 2 + expected[0]:
                        label = self._coordinate(
                            "intermediate", j - 2, self.cases[i][0], expected[0]
                        )
                    else:
                        label = self._coordinate(
                            "final", j - 2 - expected[0], self.cases[i][0], expected[0]
                        )
                    build["diagnostic"] = (
                        f"Input {self.cases[i][0]}, first difference at {label} "
                        f"(zero-based). Expected {value}, received {token[:80]}.\n"
                        + build["diagnostic"]
                    )[:1800]
                    break


class Project(Observed, Challenge):
    pass


class Video(Observed, VisionTask):
    pass


@lru_cache(maxsize=1)
def _suite():
    from domains.cpp import coordination_answers
    from domains.graphics import optics_answers
    from domains.python import planning_answers
    from domains.vision import sequences_answers

    answers = (
        coordination_answers.DATA
        | optics_answers.DATA
        | planning_answers.DATA
        | sequences_answers.DATA
    )
    need(answers.keys() == IDS, "Missing Challenge 8 fixtures")
    items = []
    for key, job in recipes():
        cls = Video if key.startswith("CV") else Project
        items.append(cls(**vars(job.build(key, answers[key]))))
    return items


def suite(smoke=False):
    return deepcopy([t for t in _suite() if not smoke or t.id.endswith("083")])


class Revised:
    """Clarify the contracts in a separate profile without changing historical prompts."""

    PACK = "challenge-8.1"
    IDS = IDS
    THREADED = THREADED

    @staticmethod
    def suite(smoke=False):
        items = suite(smoke)
        for t in items:
            t.statement = re.sub(
                r"\bbit ([124])\b", r"mask \1", t.statement, flags=re.IGNORECASE
            ).replace(
                "The three policies combine independently.",
                "For mask M in {1, 2, 4}, enable that policy iff (flags & M) != 0.\n"
                "For example, flags=5 enables masks 1 and 4 and disables mask 2.",
            )
            if t.id == "CG-089":
                t.statement = t.statement.replace(
                    "L and U be weighted ranks ceil(total/5) and ceil(4*total/5), one-based.",
                    "total be the sum of weights. L and U are the smallest intensity values\n"
                    "whose cumulative weight reaches ceil(total/5) and ceil(4*total/5),\n"
                    "respectively, scanning the histogram from low to high.",
                )
        return items
