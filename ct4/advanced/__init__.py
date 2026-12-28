"""Challenge 3 adds four projects to the unchanged Challenge 2 collection."""

from .. import expanded

PACK = "challenge-3"
DOMAINS = expanded.DOMAINS
DEPENDENCIES = (expanded,)


def additions():
    from . import dispatch, stereo, transient, raster
    return tuple(module.build() for module in (dispatch, transient, stereo, raster))


def suite(smoke=False):
    return [*additions()] if smoke else [*expanded.suite(), *additions()]
