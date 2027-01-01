"""Exercise authored systems, hidden policies and protocol separation without inference."""

import asyncio
from collections import Counter
import itertools
from random import Random
from unittest import TestCase

from bench.tasks import fingerprint
from controller import scope, systems, threadcheck
from controller.challenge import controls
from controller.rounds import protocol
from controller.tests.test_challenge import record
from controller.tests.test_core import IMAGE
from controller.tests.test_lab import answer
from domains.python import eventlog
from domains.vision import camera


class Systems(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tasks = scope.projects("all", profile=systems.PACK)

    def test_inventory_and_selection(self):
        self.assertEqual(len(self.tasks), 32)
        self.assertEqual({t.id for t in self.tasks}, systems.IDS)
        self.assertEqual(
            Counter(t.domain for t in self.tasks), dict.fromkeys(systems.DOMAINS.values(), 8)
        )
        smoke = scope.projects("all", True, systems.PACK)
        self.assertEqual(smoke, [t for t in self.tasks if t.id.endswith("071")])
        self.assertEqual(len({t.title for t in self.tasks}), 32)
        self.assertEqual(len({fingerprint(t.cases) for t in self.tasks}), 32)
        self.assertEqual(len({job.skills for _, job in systems.recipes()}), 32)
        self.assertEqual(
            threadcheck.tasks(systems.PACK), scope.projects("cpp", profile=systems.PACK)
        )
        self.assertEqual(len(systems.THREADED), 8)
        self.assertFalse(systems.IDS & scope.metadata("challenge-6.1").keys())

    def test_fixed_cases_and_no_leaks(self):
        for task in self.tasks:
            with self.subTest(key=task.id):
                self.assertEqual((len(task.cases), len(task.expected), task.dev), (28, 28, 4))
                self.assertEqual(task.parse(answer(task)), task.correct)
                self.assertGreaterEqual(len(task.editable), 2)
                self.assertEqual({r[2] for r, in task.cases[:4]}, {0})
                self.assertEqual({r[2] for r, in task.cases[4:] if r[1]}, set(range(1, 8)))
                self.assertTrue(
                    all(
                        result == [0] if not row[1] else len(result) > 1
                        for (row,), result in zip(task.cases, task.expected, strict=True)
                    )
                )
                self.assertEqual(
                    len(
                        {
                            fingerprint(src)
                            for src in (
                                task.correct,
                                {k: task.base[k] for k in task.editable},
                                *task.controls.values(),
                            )
                        }
                    ),
                    6,
                )
                for path in task.editable:
                    self.assertNotEqual(task.correct[path], task.controls["alternate"][path])
                for mode in task.modes:
                    job = task.packet(task.correct, range(4), mode)
                    self.assertEqual(set(job["files"]), set(task.base))
                    self.assertEqual(
                        job["files"], task.packet(task.correct, range(4, 28), mode)["files"]
                    )
                    self.assertEqual(len(job["stdin"].splitlines()), 4)
                if task.id in systems.THREADED:
                    self.assertIn("#include <thread>", task.base["sdk.hpp"])
                    self.assertIn("std::jthread", task.base["exercise.hpp"])
                if task.domain == "Vision":
                    self.assertIn("OpenCV (cv2)", task.prompt())
                    self.assertIn("issubset(cv.used)", task.base["probe.py"])
        copy = systems.suite()[0]
        copy.cases[0][0][0] = -1
        self.assertEqual(systems.suite(), self.tasks)

    def test_controls_reject_easy_or_equivalent_faults(self):
        for task in self.tasks:
            controls.validate(task, record(task))
            fake = record(task)
            fake["policy4"] = fake["policy2"]
            with self.assertRaisesRegex(ValueError, "distinct sets"):
                controls.validate(task, fake)
            fake["policy4"] = {m: [2, 19] for m in task.modes}
            with self.assertRaisesRegex(ValueError, "pass development"):
                controls.validate(task, fake)

    def test_preserve_corrected_profile_and_repair_budget(self):
        def version(profile):
            return protocol.settings("all", False, 131072, True, IMAGE, "3.11", profile)

        fixed, new = map(version, ("challenge-6.1", systems.PACK))
        self.assertEqual(
            fixed["code"], "6c5aa5817ca15ab35cf895f5038e823056124d070d602213f4e947b5eea271f7"
        )
        self.assertEqual(
            fixed["pack_code"], "a5cf0caa187336f97eda9c0ed2310e2c8d9a95e3f357937d9175efa2680e31d1"
        )
        self.assertTrue(new["ranked"])
        for k in ("round1", "round2", "temperature"):
            self.assertEqual(fixed[k], new[k])
        for k in ("code", "tasks", "pack_code", "generation_seeds"):
            self.assertNotEqual(fixed[k], new[k])
        self.assertEqual({k for k, _ in new["schedule"]}, systems.IDS)


class IndependentChecks(TestCase):
    def test_streams_and_queries_agree_on_new_inputs(self):
        rng = Random(7801)
        for _, front, label, query, alternate, _, _ in eventlog.CASES:
            rows = [(i, rng.randrange(9), rng.randrange(65536)) for i in range(347)]
            for policy in (True, False):
                if front != eventlog.REMOTE:
                    self.assertEqual(
                        list(front[1](iter(rows), policy)), list(front[2](iter(rows), policy))
                    )
            for x in ([0] * 17, [r[2] for r in rows], list(range(33))):
                for flags in (0, 2, 4, 6):
                    with self.subTest(label=label, flags=flags, n=len(x)):
                        self.assertEqual(query(x.copy(), flags), alternate(x.copy(), flags))
        tied = [(0, 7, 1), (1, 7, 0), (2, 8, 7)]
        for fn in (eventlog.expiry, eventlog.wheel):
            self.assertEqual(list(fn(tied, False)), [1, 0, 7])

    def test_async_retry_coalescing(self):
        rows = [(i, i % 16, i + 23) for i in range(55)]
        for fn in (eventlog.batch, eventlog.workers):
            for policy in (False, True):
                calls = Counter()
                active = peak = 0

                async def read(key):
                    nonlocal active, peak
                    calls[key] += 1
                    active += 1
                    peak = max(peak, active)
                    await asyncio.sleep(0)
                    active -= 1
                    if calls[key] == 1 and key % 3 == 0:
                        raise TimeoutError
                    return key + 7

                result = asyncio.run(fn(iter(rows), policy, read))
                self.assertEqual(
                    result, [v ^ (k + 7) if policy else v + k + 7 for _, k, v in rows]
                )
                self.assertEqual(calls, {k: 1 + int(k % 3 == 0) for k in range(16)})
                self.assertEqual((active, peak), (0, 6))

    def test_motion_continues_across_missing_frames_unless_reset_requested(self):
        points = [(0, 1, 2, -3, 10), (2, 1, 4, 2, 10), (3, 3, 1, -2, 11), (4, 1, 1, 1, 10)]
        for fn in (camera.stabilize, camera.integrate):
            self.assertEqual(fn(None, points, 0)[1], (2, 1, 6, -1, 0))
            self.assertEqual(fn(None, points, 2)[1], (2, 1, 4, 2, 0))
            self.assertEqual(fn(None, points, 6)[-1], (4, 1, -1, -1, 0))

    def test_brute_force_trajectory_with_gaps_and_ties(self):
        for fit in (camera.fit, camera.backwards):
            self.assertEqual(fit([], 0), [])
        for values in ((1, 0, -1), (-3, 4, 1), (4, -4, 4), (0, 1, 1)):
            times = (2, 7, 8)
            records = [(t, 0, 0, 0, v + 8) for t, v in zip(times, values)]
            for flags in (0, 2, 4, 6):
                solutions = []
                for path in itertools.product(range(-4, 5), repeat=3):
                    a, b, c = path
                    if max(abs(a - b), abs(b - c)) > (1 if flags & 2 else 2):
                        continue
                    losses = [min(12, (p - q) ** 2) for p, q in zip(path, values)]
                    cost = sum(losses) + 3 * (abs(a - b) + abs(b - c))
                    if flags & 4:
                        cost += 5 * abs(a - 2 * b + c)
                    solutions.append((cost, path, losses))
                best, path, losses = min(solutions)
                count = sum(cost == best for cost, _, _ in solutions)
                expected = [(t, q, loss, best, count) for t, q, loss in zip(times, path, losses)]
                for fit in (camera.fit, camera.backwards):
                    self.assertEqual(fit(records, flags), expected)
