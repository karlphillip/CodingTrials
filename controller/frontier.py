"""One new project per domain plus all Challenge 3 anchors."""
from . import advanced

PACK = "challenge-4"
DOMAINS = advanced.DOMAINS


def suite(smoke=False):
    from domains.cpp import timetable
    from domains.graphics import volume
    from domains.python import compression
    from domains.vision import tracks

    additions = [m.build() for m in (compression, timetable, tracks, volume)]
    return additions if smoke else advanced.suite() + additions
