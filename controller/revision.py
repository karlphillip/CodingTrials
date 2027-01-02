"""Second, independent unranked pilot. Do not mix receipts or ranks."""

from copy import deepcopy
from functools import lru_cache

from tools.operations import need

from . import catalog
from .systems import DOMAINS

PACK = catalog.REVISION
IDS = frozenset(f"{p}-{n:03}" for p in DOMAINS for n in range(95, 99))
THREADED = tuple(sorted(k for k in IDS if k.startswith("CP-")))


def recipes(*, clarified=False):
    from domains.cpp import contention
    from domains.graphics import spatial
    from domains.python import offline
    from domains.vision import perception

    for prefix, module in zip(
        DOMAINS, (offline, contention, perception, spatial), strict=True
    ):
        jobs = module.jobs(clarified=clarified) if module in (perception, spatial) else module.jobs()
        for i, job in enumerate(jobs, 95):
            yield f"{prefix}-{i:03}", job


@lru_cache(maxsize=2)
def _suite(clarified):
    from domains.cpp import contention_answers
    from domains.graphics import spatial_answers
    from domains.python import offline_answers
    from domains.vision import perception_answers

    expected = (
        offline_answers.DATA
        | contention_answers.DATA
        | perception_answers.DATA
        | spatial_answers.DATA
    )
    need(expected.keys() == IDS, "Missing revised pilot fixtures")
    items = [job.build(key, expected[key]) for key, job in recipes(clarified=clarified)]
    need(
        len(items) == len(IDS) and {t.id for t in items} == IDS,
        "Revised pilot membership changed",
    )
    return items


def suite(smoke=False, *, clarified=False):
    return deepcopy([t for t in _suite(clarified) if not smoke or t.id.endswith("095")])


class Clarified:
    """Same projects and evaluator with a distinct model-facing contract."""

    PACK = catalog.CLARIFIED
    IDS = IDS
    THREADED = THREADED

    @staticmethod
    def suite(smoke=False):
        return suite(smoke, clarified=True)
