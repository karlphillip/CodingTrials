"""Deadline-aware scheduling of a single accelerator with mode changes."""

from random import Random
from controller.challenge.functions import make


def records():
    for k in range(28):
        rng = Random(8529+k)
        horizon = 10+k
        if k == 27:
            # Both prefixes can start the last job at the release time.
            yield [horizon, 2, 0, 3, 2, 14, 5, 1, 0, 0, 1, 14, 5, 0, 0, 20, 2, 24, 8, 2, 3]
            continue
        if k % 5 == 0:
            yield [horizon, 2, 0, 0, 2, 5, 1, 0, 0, 0, 3, 8, 2, 0, 1]
            continue
        jobs = [(1, 2, 3, 5, 0, 0), (0, 1, 2, 2, 1, 0),
                (2, 1, 5, 8, 1, 1), (0, 3, 5, 4, 1, 0)]
        for i in range(4, 5+k//4):
            release = rng.randrange(horizon//2)
            jobs.append((release, rng.randrange(1, 5), rng.randrange(release+1, horizon+1),
                         rng.randrange(1, 12), rng.randrange(3), rng.choice([0, 0, 1 << rng.randrange(i)])))
        yield [horizon, 1+k%3, 0] + [v for job in jobs for v in job]


def search(a):
    from functools import lru_cache
    horizon, setup, initial = a[:3]
    jobs = [a[j:j+6] for j in range(3, len(a), 6)]

    @lru_cache(None)
    def visit(done, mode, time):
        best = (0, time, ())
        for j, (ready, cost, due, value, target, req) in enumerate(jobs):
            if done >> j & 1 or req & ~done:
                continue
            end = max(ready, time + setup*(target != mode)) + cost
            if end <= min(horizon, due):
                score, finish, ids = visit(done | 1 << j, target, end)
                best = min(best, (score-value, finish, (j,)+ids))
        return best
    score, finish, ids = visit(0, initial, 0)
    return [-score, finish, *ids]


def frontier(a):
    h, delay, start = a[:3]
    pending = {(0, start, 0): (0, ())}
    best = (0, 0, ())
    while pending:
        following = {}
        for (used, last, t), (gain, path) in pending.items():
            best = min(best, (-gain, t, path))
            for j in range((len(a)-3)//6):
                r, duration, deadline, weight, new, dependencies = a[3+6*j:9+6*j]
                if dependencies & used != dependencies or used & (1 << j):
                    continue
                when = t if new == last else t+delay
                finish = max(r, when)+duration
                if finish > deadline or finish > h:
                    continue
                key = (used+(1 << j), new, finish)
                candidate = (gain+weight, path+(j,))
                if key not in following or following[key][1] > candidate[1]:
                    following[key] = candidate
        pending = following
    return [-best[0], best[1], *best[2]]


def build():
    task = make("PY-045", "Schedule dependent inference jobs before sensor deadlines", """
    process(a) receives [horizon, switchTime, initialMode] and up to 11 jobs
    [release, duration, deadline, reward, mode, prerequisitesMask] with zero-based IDs
    in input order. All values are nonnegative integers. Rewards and durations are positive.
    A single accelerator starts at time zero. Choose any subset and order. Jobs run once,
    without preemption, after all prerequisite bits have completed. Changing mode costs
    switchTime immediately after the previous job (or at zero), and can overlap waiting
    for release. Start computation at the earliest permitted time for that order.
    Completion must be at or before both the deadline and horizon. Maximize total reward,
    then minimize finish time, then choose the lexicographically smallest ID sequence.
    Return [reward, finish, *ids], with [0,0] for the empty schedule. Losing a lexicographic
    tie by discarding a later partial path can matter if a future job waits for release.
    """, records(), search, frontier,
                ("end <= min", "end < min"), ("req & ~done", "False"),
                ("max(ready, time + setup*(target != mode))", "max(ready, time) + setup*(target != mode)"))
    task.base["engine.py"] = """def process(a):
    horizon, setup, mode = a[:3]
    t = score = used = 0
    selected = []
    for i in sorted(range((len(a)-3)//6), key=lambda j: a[5+6*j]):
        ready, cost, due, value, target, req = a[3+6*i:9+6*i]
        end = max(t, ready) + cost + setup*(target != mode)
        if end <= min(horizon, due) and req & used == req:
            t, mode = end, target
            selected.append(i)
            used |= 1 << i
            score += value
    return [score, t, *selected]
"""
    return task
