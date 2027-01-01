"""Independent small oracles and controls for the unranked interaction pilot."""

import asyncio
import itertools
from collections import Counter
from types import SimpleNamespace
from unittest import TestCase

from bench.tasks import fingerprint
from controller import interactions, scope, systems, threadcheck
from controller.challenge import controls
from controller.rounds import protocol
from controller.tests.test_challenge import record
from controller.tests.test_core import IMAGE
from controller.tests.test_lab import answer
from domains.python import recovery
from domains.vision import reacquire


class Pilot(TestCase):
    def test_inventory_and_controls(self):
        pack = interactions.PACK
        tasks = scope.projects("all", profile=pack)
        self.assertEqual(len(tasks), 8)
        self.assertEqual({t.id for t in tasks}, interactions.IDS)
        self.assertEqual(
            Counter(t.domain for t in tasks), dict.fromkeys(systems.DOMAINS.values(), 2)
        )
        self.assertEqual(
            scope.projects("all", True, pack), [t for t in tasks if t.id.endswith("081")]
        )
        self.assertEqual(threadcheck.tasks(pack), scope.projects("cpp", profile=pack))
        self.assertTrue(interactions.IDS.isdisjoint(scope.metadata(systems.PACK)))
        self.assertEqual(len({fingerprint(t.cases) for t in tasks}), 8)
        metadata = scope.metadata(pack)
        for t, (key, recipe) in zip(tasks, interactions.recipes(), strict=True):
            with self.subTest(key=key):
                self.assertEqual(t.id, key)
                self.assertEqual(list(recipe.skills), metadata[key]["contract"]["skills"])
                self.assertEqual((len(t.cases), t.dev, len(t.expected)), (28, 4, 28))
                self.assertEqual(t.parse(answer(t)), t.correct)
                self.assertEqual(len(t.editable), 2)
                self.assertEqual({row[2] for (row,) in t.cases[:4]}, {0})
                self.assertEqual({row[2] for (row,) in t.cases[4:] if row[1]}, set(range(1, 8)))
                for (row,), expected in zip(t.cases, t.expected, strict=True):
                    self.assertTrue(all(type(v) is int and abs(v) < 2**53 for v in expected))
                    self.assertTrue(len(expected) > 1 if row[1] else expected == [0])
                for path in t.editable:
                    self.assertNotEqual(t.correct[path], t.controls["alternate"][path])
                    self.assertNotIn(t.correct[path], t.prompt())
                controls.validate(t, record(t))
                altered = record(t)
                altered["policy1"] = {m: [0, 27] for m in t.modes}
                with self.assertRaisesRegex(ValueError, "pass development"):
                    controls.validate(t, altered)
                bad = record(t)
                bad["policy4"] = bad["policy2"]
                with self.assertRaisesRegex(ValueError, "distinct sets"):
                    controls.validate(t, bad)
        tasks[0].cases[0][0][0] = -1
        self.assertGreaterEqual(interactions.suite()[0].cases[0][0][0], 0)

    def test_protocol_and_matching(self):
        def plan(pack, domain="all", smoke=False):
            spec = protocol.settings(domain, smoke, 131072, True, IMAGE, "3.12.3", pack)
            return {"protocol": spec, "protocol_id": fingerprint(spec)}

        prior = plan(systems.PACK)["protocol"]
        self.assertEqual(
            prior["code"], "34c719400cb8358c2567205076ef8bf45529abd664d7bebe1413a30afd04172e"
        )
        self.assertEqual(
            prior["pack_code"], "46bb36bc60a55668fced6eb84353a7c010f5212eab8d7600ca85c7952bbac962"
        )
        run = plan(interactions.PACK)
        p = run["protocol"]
        self.assertEqual(p["primary"], "round1")
        self.assertFalse(p["ranked"])
        self.assertEqual({k for k, _ in p["schedule"]}, interactions.IDS)
        self.assertEqual(len(p["schedule"]), 8)
        for k in ("round1", "round2", "temperature", "repeats"):
            self.assertEqual(p[k], prior[k])
        for k in ("pack_code", "code", "tasks", "generation_seeds"):
            self.assertNotEqual(p[k], prior[k])
        protocol.match(run, run)
        with self.assertRaises(ValueError):
            protocol.match(run, plan(systems.PACK))
        for sub in (plan(interactions.PACK, "cpp"), plan(interactions.PACK, smoke=True)):
            with self.assertRaises(ValueError):
                protocol.match(sub, sub)
        for task in threadcheck.tasks(interactions.PACK):
            job = threadcheck.packet(task, task.correct)
            self.assertIn("-fsanitize=thread", job["files"]["CMakeLists.txt"])
            self.assertEqual(len(job["stdin"].splitlines()), 28)


class Oracles(TestCase):
    def test_cancel_twice_while_undoing(self):
        class Store:
            def __init__(self):
                self.log = []
                self.starts = Counter()

            async def prepare(self, key, amount):
                self.starts[key] += 1
                await asyncio.sleep(0)
                if key == 2 and self.starts[key] == 1:
                    raise TimeoutError
                return key != 5

            async def release(self, key):
                if key == 2:
                    for _ in range(2):
                        self.parent.cancel()
                        await asyncio.sleep(0)
                self.log.append(key)

        async def run(fn):
            db = Store()
            rows = [(4, 9), (2, 1), (5, 8), (4, 3)]
            db.parent = asyncio.create_task(fn(rows, db, 0))
            with self.assertRaises(asyncio.CancelledError):
                await db.parent
            self.assertEqual(db.starts, {2: 2, 4: 1, 5: 1})
            self.assertEqual(db.log, [2, 4])
            self.assertEqual(asyncio.all_tasks(), {asyncio.current_task()})

        for fn in (recovery.settle, recovery.staged):
            asyncio.run(run(fn))

    def test_interval_subsets_include_empty_and_class_ties(self):
        trace = [(1, 1, a) for a in (5, 34, 11, 45, 22, 44, 55, 17, 42)]
        for flags in (0, 2, 4, 6):
            expected = []
            for n in range(1, len(trace) + 1):
                valid = []
                for chosen in itertools.product((0, 1), repeat=n):
                    indices = [i for i, take in enumerate(chosen) if take]
                    for i, j in itertools.pairwise(indices):
                        a, b = trace[i][2], trace[j][2]
                        if i + bool(flags & 2) >= j - b % 11 or (flags & 4 and a % 3 == b % 3):
                            break
                    else:
                        valid.append((sum(trace[i][2] % 17 - 5 for i in indices), len(indices)))
                best = max(v for v, _ in valid)
                sizes = [size for v, size in valid if v == best]
                expected.append((best, len(sizes), min(sizes)))
            for fn in (recovery.schedule, recovery.endings):
                self.assertEqual(fn(trace, flags), expected)

    def test_buried_expiration_and_last_key_order(self):
        def push(k, d, kind=3):
            return SimpleNamespace(key=k, delta=d, kind=kind)

        stream = [push(1, 11), push(1, -5)] + [push(3, 0, 0)] * 51 + [push(3, 1), push(1, 0, 1)]
        for fn in (recovery.revise, recovery.replay):
            self.assertEqual(list(fn(stream, 0))[-2:], [(3, 1, 7), (1, 0, 1)])
            rows = [push(1, 4), push(1, 3), push(1, 0, 2)]
            self.assertEqual(list(fn(rows, 1))[-1], (1, 0, 0))
        data = [(1, 0, -4), (2, 0, -2), (1, 0, 1)]
        for fn in (recovery.windows, recovery.ordered):
            self.assertEqual(list(fn(data, 0)), [(4, 0, 0), (2, 2, 1), (-1, 3, 1)])

    def test_identity_across_a_blank_frame(self):
        # Both endpoints have equal unary cost for labels 0 and 1. Reusing an
        # identity across the gap costs 7 or 14, so only the two swaps are optimal.
        obs = [(0, 0, 1, 1, 165), (2, 0, 4, 5, 165)]
        for fn in (reacquire.identities, reacquire.forward_tracks):
            self.assertEqual(fn(obs, 3, 6), [(0, 0, 0, 40, 2), (2, 0, 1, 40, 2)])
            self.assertEqual(fn(obs, 3, 0), [(0, 0, 0, 40, 2), (2, 0, 1, 40, 2)])

    def test_flat_stereo_preserves_multiplicity_before_temporal_prior(self):
        points = [(t, j, d, 0, 0) for t in range(2) for j in range(9) for d in range(1, 7)]
        for fn in (reacquire.align, reacquire.sparse_paths):
            for flags in (2, 6):
                expected = [
                    (t, j, 1200, 0, 1 if t and flags & 4 else 6) for t in range(2) for j in range(9)
                ]
                self.assertEqual(fn(points, 2, flags), expected)
