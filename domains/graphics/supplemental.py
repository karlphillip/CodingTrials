"""Diagnostic pairs. Each fault maps A to B and leaves the original cases unchanged."""
from . import camera, lighting, raster, volume


def clip_weight(a):
    a[5::5] = [min(w, 16) for w in a[5::5]]
    return a


def drop_alpha(a):
    a[6::6] = [0 if v == 1 else v for v in a[6::6]]
    return a


PAIRS = {
    # The principal point is always (640, 360). An off-center sensor changes both projections.
    "CG-008": (
        camera.oracle, lambda a: [*a[:31], 640, 360],
        ([0, 0, 0, 0, 0, 0, 0, 0, 0, 1, 0, 0, 10, 0, 0, 0, 0, 0, 0, 0, 0, 0, 1, 0, 0, 0, 1, 0, 0, 100, 100, 25, 30], [25.0, 30.0, 10.0, 15.0, 30.0, 10.0]),
        ([0, 0, 0, 0, 0, 0, 0, 0, 0, 1, 0, 0, 10, 0, 0, 0, 0, 0, 0, 0, 0, 0, 1, 0, 0, 0, 1, 0, 0, 100, 100, 640, 360], [640.0, 360.0, 10.0, 630.0, 360.0, 10.0]),
    ),
    # Albedo is always 0.8. A perfectly absorbing surface must yield black despite a visible light.
    "CG-024": (
        lighting.oracle, lambda a: [*a[:3], 0.8, *a[4:]],
        ([1, 1, 0, 0, 1, 1, 0, 1, 1, 1, 1, 0, 0, 1, 1, 1, 0, 0, 1, 1, 1, 1, 1, 0, 1, 1, 1], [0.0, 0.0, 0.0]),
        ([1, 1, 0, 0.8, 1, 1, 0, 1, 1, 1, 1, 0, 0, 1, 1, 1, 0, 0, 1, 1, 1, 1, 1, 0, 1, 1, 1], [0.38197186342054884, 0.38197186342054884, 0.38197186342054884]),
    ),
    # Reciprocal weights never exceed 10. Capping them at 16 changes interpolation when a vertex has weight 32.
    "CG-045": (
        raster.oracle, clip_weight,
        ([1, 1, 0, 0, 1, 32, 255, 4, 0, 1, 1, 0, 0, 4, 1, 1, 0], [0, 247, -1, 0, -1, 0, -1, 0]),
        ([1, 1, 0, 0, 1, 16, 255, 4, 0, 1, 1, 0, 0, 4, 1, 1, 0], [0, 240, -1, 0, -1, 0, -1, 0]),
    ),
    # No interval uses alpha 1. Treating it as transparent loses a one-level change on a high-contrast sample.
    "CG-046": (
        volume.oracle, drop_alpha,
        ([1, 0, 0, 1, 1, 255, 1, 0], [1, 1, 1]),
        ([1, 0, 0, 1, 1, 255, 0, 0], [0, 1, 1]),
    ),
}
