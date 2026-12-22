"""Optional additional native validation of bundled project reference sources only."""

import sys
from dataclasses import replace
from itertools import chain
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from engineering import evaluate, tasks
from labworker import launch

SEEDS = (11, 23, 101, 909, 20261222)


def check(key):
    parts = [tasks.project(key, seed) for seed in SEEDS]
    task = replace(
        parts[0],
        cases=list(chain.from_iterable(t.cases for t in parts)),
        expected=list(chain.from_iterable(t.expected for t in parts)),
        dev=0,
    )
    result = evaluate.batch(task, task.correct, launch.run, "hidden")
    if result["status"] != "pass":
        raise RuntimeError(f"{key} failed. {result}")
    print(key, len(task.cases), result["status"], flush=True)


if __name__ == "__main__":
    for key in sorted(tasks.data.SPECS):
        check(key)
