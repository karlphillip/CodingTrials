"""Challenge 3 adds four projects to the unchanged Challenge 2 collection."""

from . import expanded

PACK = "challenge-3"
DOMAINS = expanded.DOMAINS


def additions():
    from domains.cpp import transient
    from domains.graphics import raster
    from domains.python import dispatch
    from domains.vision import stereo
    return tuple(module.build() for module in (dispatch, transient, stereo, raster))


def suite(smoke=False):
    return [*additions()] if smoke else [*expanded.suite(), *additions()]
