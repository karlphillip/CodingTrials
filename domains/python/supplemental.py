"""Diagnostic pairs. Each fault maps A to B and leaves the original cases unchanged."""
from . import compression, dispatch, streams


PAIRS = {
    # Lag is always shorter than one window. Capping it at one window can discard a valid late arrival.
    "PY-041": (
        streams.aggregate, lambda a: [a[0], min(a[0], a[1]), *a[2:]],
        ([2, 6, 6, 1, 7, 0, 2, 9], [0, 2, 9, 8, 7]),
        ([2, 2, 6, 1, 7, 0, 2, 9], [1, 8, 7]),
    ),
    # Capacity never exceeds four. A fifth simultaneous lease exposes an artificial queue limit.
    "PY-042": (
        streams.leases, lambda a: [min(a[0], 4), *a[1:]],
        ([5, 0, 1, 1, 9, 0, 2, 1, 9, 0, 3, 1, 9, 0, 4, 1, 9, 0, 5, 1, 9], [0, 1, 1, 0, 2, 1, 2, 0, 3, 1, 2, 3, 0, 4, 1, 2, 3, 4, 0, 5, 1, 2, 3, 4, 5]),
        ([4, 0, 1, 1, 9, 0, 2, 1, 9, 0, 3, 1, 9, 0, 4, 1, 9, 0, 5, 1, 9], [0, 1, 1, 0, 2, 1, 2, 0, 3, 1, 2, 3, 0, 4, 1, 2, 3, 4, 1, 4, 1, 2, 3, 4]),
    ),
    # Every schedule starts in mode zero. Switching unnecessarily can miss the only deadline.
    "PY-045": (
        dispatch.search, lambda a: [*a[:2], 0, *a[3:]],
        ([2, 2, 1, 0, 2, 2, 5, 1, 0], [5, 2, 0]),
        ([2, 2, 0, 0, 2, 2, 5, 1, 0], [0, 0]),
    ),
    # All windows are 10. A window of 1 forbids copying a period-two sequence from distance 2.
    "PY-046": (
        compression.encode, lambda a: [10, *a[1:]],
        ([1, 0, 1, 0, 1, 0, 1], [30, 6, 0, 0, 0, 1, 0, 0, 0, 1, 0, 0, 0, 1]),
        ([10, 0, 1, 0, 1, 0, 1], [21, 3, 0, 0, 0, 1, 1, 2, 4]),
    ),
}
