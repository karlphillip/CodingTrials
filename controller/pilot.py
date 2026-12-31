"""Experimental, unranked two-round suite. Never part of the historical union."""
from .challenge import Challenge
from .core.catalog import SHARED
from .expanded import fixture

PACK = "challenge-5-pilot"


class VisionTask(Challenge):
    def prompt(self):
        return super().prompt().replace("Python 3.11. Use the standard library only.",
                                        "Python 3.11. Use the standard library, NumPy and OpenCV (cv2).", 1)


def python_case(key, title, spec, rows, oracle, consumer, reference, alternate, starter, faults):
    locked = {"main.py": (SHARED / "main.py").read_text(), "probe.py": consumer}
    task = fixture(key, title, spec, rows, oracle, locked,
                   {"engine.py": reference}, {"engine.py": alternate}, {"engine.py": starter},
                   {name: {"engine.py": code} for name, code in faults.items()})
    if key.startswith("CV-"):
        task = VisionTask(**vars(task))
    if key.endswith("051"):
        task.difficulty = "Expert"
    return task


def suite(smoke=False):
    from domains.cpp import leases, recorder
    from domains.graphics import reparent, rendergraph
    from domains.python import async_batch, median
    from domains.vision import optical, rectify

    pairs = ((median, async_batch), (leases, recorder), (optical, rectify), (reparent, rendergraph))
    return [mod.build() for pair in pairs for mod in pair[:1 if smoke else 2]]
