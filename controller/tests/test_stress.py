"""Small independent examples complement the full native control checks."""

from collections import Counter
from itertools import permutations
from unittest import TestCase
from unittest.mock import patch

from bench.tasks import fingerprint
from controller import scope, stress, threadcheck
from controller.challenge import controls
from controller.rounds import attempt, protocol
from controller.tests.test_challenge import record
from controller.tests.test_composition import IMAGE
from controller.tests.test_lab import answer
from domains.python import dynamic
from domains.vision import motion
from engineering import evaluate


class Calibration(TestCase):
    def test_inventory(self):
        items = scope.projects("all", profile=stress.PACK)
        self.assertEqual(
            Counter(t.domain for t in items),
            {"C++": 4, "Python": 4, "Vision": 4, "Graphics": 4},
        )
        self.assertEqual({t.id for t in items}, stress.IDS)
        self.assertEqual(len({t.title for t in items}), 16)
        self.assertEqual(
            {t.id for t in stress.suite(True)},
            {t.id for t in items if t.id.endswith("091")},
        )
        self.assertEqual(
            threadcheck.tasks(stress.PACK), [t for t in items if t.id.startswith("CP")]
        )
        for task in items:
            with self.subTest(task=task.id):
                self.assertEqual(
                    (len(task.editable), task.dev, len(task.cases), len(task.expected)),
                    (3, 4, 28, 28),
                )
                self.assertEqual({r[2] for r, in task.cases[:4]}, {0, 1, 2, 4})
                self.assertEqual({r[2] for r, in task.cases[4:] if r[1]}, set(range(8)))
                self.assertIn("(flags & M) == M", task.prompt())
                self.assertEqual(task.parse(answer(task)), task.correct)
                self.assertEqual(
                    len({fingerprint(v) for v in task.controls.values()}), 4
                )
                for name in task.editable:
                    self.assertNotEqual(
                        task.correct[name], task.controls["alternate"][name]
                    )
                    self.assertNotIn(task.correct[name], task.prompt())
                for row in task.expected:
                    self.assertTrue(all(type(v) is int and abs(v) < 2**53 for v in row))
                controls.validate(task, record(task))
                bad = record(task)
                bad["policy4"] = bad["policy1"]
                with self.assertRaisesRegex(ValueError, "distinct sets"):
                    controls.validate(task, bad)

    def test_budgets_and_matching(self):
        def plan(pack, domain="all", smoke=False):
            spec = protocol.settings(domain, smoke, 131072, True, IMAGE, "3.12.3", pack)
            return {"protocol": spec, "protocol_id": fingerprint(spec)}

        original = plan("challenge-8.1")
        self.assertEqual(
            original["protocol_id"],
            "e066b7fd5fb81960c5ab195688178cb8dddb9f97466d3cc4908e5618f2996cf8",
        )
        new = plan(stress.PACK)
        config = new["protocol"]
        self.assertEqual(config["round1"], {"max_tokens": 16384, "timeout_s": 360})
        self.assertEqual(
            config["round2"], dict(original["protocol"]["round2"], deadline_s=300)
        )
        self.assertFalse(config["ranked"])
        self.assertEqual(config["primary"], "round1")
        self.assertEqual(len(config["schedule"]), 16)
        protocol.match(new, new)
        with self.assertRaises(ValueError):
            protocol.match(new, original)
        for part in (plan(stress.PACK, "python"), plan(stress.PACK, smoke=True)):
            with self.assertRaises(ValueError):
                protocol.match(part, part)

    def test_development_location(self):
        for t in stress.suite(True):

            def worker(job, image, task=t):
                rows = []
                for i, expected in enumerate(task.expected[: task.dev]):
                    vals = expected.copy()
                    if i == 0:
                        vals[-1] += 1
                    rows.append(" ".join(map(str, [len(vals), *vals])))
                return {"status": "ok", "stdout": "\n".join(rows)}

            trial = {"reply": {"failure": None, "content": answer(t)}}
            with patch.object(evaluate, "docker", worker):
                attempt.grade(t, trial, IMAGE)
            self.assertNotIn("hidden", trial)
            msg = attempt.body(t, "fixture", [trial])["messages"][-1]["content"]
            self.assertIn("First mismatch in", msg)
            self.assertNotIn(str(t.cases[-1][0]), msg)

    def test_singleton_small_oracles(self):
        votes = [(0, 1, 3), (1, 2, 4), (2, 0, 2), (4, 1, 7)]
        for flags in range(8):
            outcomes = []
            for path in permutations(range(5)):
                if flags & 2 and path.index(0) > path.index(4):
                    continue
                cost = sum(v for a, b, v in votes if path.index(a) > path.index(b))
                if flags & 5 == 5:
                    cost += sum(abs(i - j) for i, j in enumerate(path))
                outcomes.append((cost, path))
            optimum, path = min(outcomes)
            expected = [(optimum, sum(x == optimum for x, _ in outcomes), *path)]
            for fn in (dynamic.order, dynamic.prefix_order):
                self.assertEqual(fn(5, votes, flags), expected)

    def test_parallel_edges_and_disconnected_vertices(self):
        # A triangle with edge multiplicities 2,3,5 has 6+10+15 spanning trees.
        edges = [(0, 1, 1, 2), (0, 2, 1, 3), (1, 2, 1, 5)]
        for fn in (dynamic.kruskal, dynamic.contract_forest):
            self.assertEqual(list(fn(4, edges, 0)), [(2, 2, 31), (3, 1, 5)])

    def test_rollback_and_persistence(self):
        for fn in (dynamic.rollback, dynamic.bisect_time):
            self.assertEqual(
                list(fn(3, [(0, 1, 0, 1), (1, 2, 1, 2)], 0)),
                [(2, 5), (1, 9), (2, 5)] + [(3, 3)] * 9,
            )
        for fn in (dynamic.versions, dynamic.differences):
            updates = [(0, 0, 2, 2), (1, 1, 2, -1), (1, 0, 1, 4)]
            self.assertEqual(list(fn(3, updates, 0)), [(6, 12), (2, 3), (12, 18)])
            self.assertEqual(list(fn(3, updates, 5)), [(0, 0), (2, 2), (2, 6)])

    def test_motion_tie_count_and_loop_closure(self):
        def moves(s, row, flags):
            return [(0, 1 - s, 0), (1, s, 0)]

        for fn in (motion.forward, motion.backward):
            self.assertEqual(fn([(1,)] * 3, 0, moves, 0), (0, 8, 0, 0, 0))
            self.assertEqual(fn([(1,)] * 3, 6, moves, 0), (0, 4, 0, 0, 1))
