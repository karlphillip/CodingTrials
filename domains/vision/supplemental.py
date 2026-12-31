"""Diagnostic pairs. Each fault maps A to B and leaves the original cases unchanged."""
from . import stereo, tracking, tracks


def crop(a):
    w, h, penalty = a[:3]
    cols = min(w, 3)
    return [cols, h, penalty, *(a[3+y*w+x] for y in range(h) for x in range(cols))]


PAIRS = {
    # Pitch always equals width plus two. Reading a wider stride as width plus two can erase a real component.
    "CV-041": (
        tracking.labels, lambda a: [*a[:2], a[0]+2, *a[3:4+(a[0]+2)*a[1]]],
        ([2, 2, 6, 5, 5, 0, 0, 0, 0, 0, 5, 0, 0, 0, 0, 0], [1, 0, 1, 0]),
        ([2, 2, 4, 5, 5, 0, 0, 0, 0, 0, 5, 0], [0, 0, 0, 0]),
    ),
    # Every seam has exactly three columns. The only zero-cost path here stays in the fourth column.
    "CV-044": (
        tracking.seam, crop,
        ([4, 2, 3, 7, 7, 7, 0, 7, 7, 7, 0], [0, 3, 3]),
        ([3, 2, 3, 7, 7, 7, 7, 7, 7], [14, 0, 0]),
    ),
    # Smoothness penalties are always (3, 9). A different valid pair changes the selected disparities.
    "CV-045": (
        stereo.accumulate, lambda a: [*a[:3], 3, 9, *a[5:]],
        ([3, 1, 3, 1, 2, 0, 0, 0, 0, 0, 0, 1], [0, -1, -1]),
        ([3, 1, 3, 3, 9, 0, 0, 0, 0, 0, 0, 1], [0, 0, -1]),
    ),
    # Motion weights range from 1 to 3. A zero weight must turn off the acceleration cost.
    "CV-046": (
        tracks.track, lambda a: [*a[:3], max(a[3], 1), *a[4:]],
        ([3, 3, 20, 0, 0, 0, 0, 1, 1, 20, 2, 2, 20, 0, 0, 0, 1, 1, 20, 2, 2, 20, 5, 0, 0, 1, 1, 20, 2, 2, 20], [0, 0, 0, 0]),
        ([3, 3, 20, 1, 0, 0, 0, 1, 1, 20, 2, 2, 20, 0, 0, 0, 1, 1, 20, 2, 2, 20, 5, 0, 0, 1, 1, 20, 2, 2, 20], [5, 0, 0, 0]),
    ),
}
