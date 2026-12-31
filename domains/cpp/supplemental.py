"""Diagnostic pairs. Each fault maps A to B and leaves the original cases unchanged."""
from . import allocator, telemetry, timetable, transient


def cap_size(a):
    a[7::4] = [min(s, 4) for s in a[7::4]]
    return a


PAIRS = {
    # Window widths cover 4–7. A legal width of 8 must retain a packet seven positions ahead.
    "CP-041": (
        telemetry.oracle, lambda a: [*a[:2], min(a[2], 7), *a[3:]],
        ([16, 0, 8, 0, 7, 88], [0, 0, 128, 0]),
        ([16, 0, 7, 0, 7, 88], [0, 0, 0, 0]),
    ),
    # The alignment probe always uses 4. With alignment 16 the address 3 must round to 16.
    "CP-042": (
        allocator.oracle, lambda a: [*a[:2], 4, *a[3:]],
        ([32, 3, 16, 1, 1, 4, 4], [16, 0, 1, 28]),
        ([32, 3, 4, 1, 1, 4, 4], [4, 0, 1, 28]),
    ),
    # All resource sizes are at most 4 bytes. A five-byte request must fail in a four-byte arena.
    "CP-045": (
        transient.oracle, cap_size,
        ([4, 0, 1, 1, 2, 0, 1, 5, 1], [0, -1]),
        ([4, 0, 1, 1, 2, 0, 1, 4, 1], [0, 4, 0]),
    ),
    # All budgets are positive. Treating a zero budget as one incorrectly allows the only paid link.
    "CP-046": (
        timetable.oracle, lambda a: [a[0], max(a[1], 1), *a[2:]],
        ([2, 0, 0, 0, 1, 1, 0, 1, 1], [-1, -1, -1]),
        ([2, 1, 0, 0, 1, 1, 0, 1, 1], [1, 1, 0]),
    ),
}
