"""Unranked pilot for interactions across state changes and pipeline stages."""

from copy import deepcopy
from functools import lru_cache

from tools.operations import need

from .systems import DOMAINS

PACK = "challenge-8-pilot"
IDS = frozenset(f"{p}-{n:03}" for p in DOMAINS for n in (81, 82))
THREADED = ("CP-081", "CP-082")


def recipes():
    from domains.cpp import isolation
    from domains.graphics import compositor
    from domains.python import recovery
    from domains.vision import reacquire

    for prefix, module in (
        ("PY", recovery),
        ("CP", isolation),
        ("CV", reacquire),
        ("CG", compositor),
    ):
        for i, job in enumerate(module.jobs(), 81):
            yield f"{prefix}-{i:03}", job


@lru_cache(maxsize=1)
def _suite():
    from domains.cpp import isolation_answers
    from domains.graphics import compositor_answers
    from domains.python import recovery_answers
    from domains.vision import reacquire_answers

    answers = (
        isolation_answers.DATA
        | compositor_answers.DATA
        | recovery_answers.DATA
        | reacquire_answers.DATA
    )
    need(answers.keys() == IDS, "Missing Challenge 8 pilot fixtures")
    return [job.build(key, answers[key]) for key, job in recipes()]


def suite(smoke=False):
    return deepcopy([t for t in _suite() if not smoke or t.id.endswith("081")])
