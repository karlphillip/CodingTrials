"""Contract, feedback and small independent oracles for the ranked collection."""

import itertools
from collections import Counter
from unittest import TestCase
from unittest.mock import patch

from bench.tasks import fingerprint
from controller import composition as pack
from controller import interactions, scope, threadcheck
from controller.challenge import controls
from controller.rounds import attempt, protocol
from controller.tests.test_challenge import record
from controller.tests.test_lab import answer, mock_worker
from domains.python import planning
from domains.vision import sequences
from engineering import evaluate

IMAGE = "sha256:dbc5f6b6932989e76d526f2c0f600a66d16ea207b23c029f9de329c1f1d38726"


class Collection(TestCase):
    def test_inventory(self):
        items = scope.projects("all", profile=pack.PACK)
        self.assertEqual(len(items), 32)
        self.assertEqual({t.id for t in items}, pack.IDS)
        self.assertTrue(pack.IDS.isdisjoint(interactions.IDS))
        self.assertEqual(
            Counter(t.domain for t in items),
            dict.fromkeys(("C++", "Python", "Graphics", "Vision"), 8),
        )
        self.assertEqual(len({t.title for t in items}), 32)
        self.assertEqual(len({fingerprint(t.cases) for t in items}), 32)
        self.assertEqual([t for t in items if t.id.endswith("083")], pack.suite(True))
        metadata = scope.metadata(pack.PACK)
        for t, (key, job) in zip(items, pack.recipes(), strict=True):
            with self.subTest(key=key):
                self.assertEqual(key, t.id)
                self.assertEqual(list(job.skills), metadata[key]["contract"]["skills"])
                self.assertEqual((len(t.cases), t.dev, len(t.expected)), (28, 4, 28))
                self.assertEqual({v[0][2] for v in t.cases[:4]}, {0})
                self.assertEqual(
                    {r[2] for (r,) in t.cases[4:] if r[1]}, set(range(1, 8))
                )
                for (case,), values in zip(t.cases, t.expected, strict=True):
                    self.assertTrue(
                        all(type(v) is int and abs(v) < 2**53 for v in values)
                    )
                    if not case[1]:
                        self.assertEqual(values, [0])
                    elif not case[2]:
                        self.assertEqual(len(values), 2 + sum(values[:2]))
                    else:
                        self.assertEqual(len(values), 6)
                self.assertEqual(t.parse(answer(t)), t.correct)
                self.assertEqual(len(t.editable), 2)
                for path in t.editable:
                    self.assertNotEqual(t.correct[path], t.controls["alternate"][path])
                    self.assertNotIn(t.correct[path], t.prompt())
                controls.validate(t, record(t))
                bad = record(t)
                bad["policy4"] = bad["policy1"]
                with self.assertRaisesRegex(ValueError, "distinct sets"):
                    controls.validate(t, bad)
        items[0].expected[0].clear()
        self.assertTrue(pack.suite()[0].expected[0])

    def test_revised_contracts(self):
        revised = pack.Revised.PACK
        tasks = scope.projects("all", profile=revised)
        self.assertEqual(threadcheck.tasks(revised), [t for t in tasks if t.id in pack.THREADED])
        for old, new in zip(pack.suite(), tasks, strict=True):
            self.assertNotEqual(old.prompt(), new.prompt())
            self.assertIn("(flags & M) != 0", new.prompt())
            self.assertNotRegex(new.statement, r"(?i)\bbit [124]\b")
            if new.id == "CG-089":
                self.assertIn("smallest intensity values", new.prompt())
            new.statement = old.statement
            self.assertEqual(old, new)

    def test_threadcheck(self):
        tasks = threadcheck.tasks(pack.PACK)
        self.assertEqual(tasks, scope.projects("cpp", profile=pack.PACK))
        self.assertEqual(len({t.correct["service.hpp"] for t in tasks}), 8)
        for t in tasks:
            packet = threadcheck.packet(t, t.correct)
            self.assertIn("-fsanitize=thread", packet["files"]["CMakeLists.txt"])
            self.assertEqual(len(packet["stdin"].splitlines()), 28)

    def test_prior_protocol_and_ranking(self):
        def plan(profile, domain="all", smoke=False):
            spec = protocol.settings(
                domain, smoke, 131072, True, IMAGE, "3.12.3", profile
            )
            return {"protocol": spec, "protocol_id": fingerprint(spec)}

        pilot = plan(interactions.PACK)
        self.assertEqual(
            pilot["protocol_id"],
            "df4669706e9935300c64fe92f8d896b281e6386b8c61774faa2b5b3e67ae4154",
        )
        full = plan(pack.PACK)
        self.assertEqual(
            full["protocol_id"],
            "59814260fe1dbba24e8f04071b93b0ffa1072fa3af86db69431d37cb86fe6b32",
        )
        revised = plan(pack.Revised.PACK)
        self.assertTrue(revised["protocol"]["ranked"])
        with self.assertRaisesRegex(ValueError, "identical"):
            protocol.match(revised, full)
        spec = full["protocol"]
        self.assertTrue(spec["ranked"])
        self.assertEqual(spec["primary"], "round1")
        self.assertEqual({k for k, _ in spec["schedule"]}, pack.IDS)
        for field in ("round1", "round2", "temperature", "repeats"):
            self.assertEqual(spec[field], pilot["protocol"][field])
        protocol.match(full, full)
        for other in (pilot, plan(pack.PACK, "python"), plan(pack.PACK, smoke=True)):
            self.assertFalse(other["protocol"]["ranked"])
            with self.assertRaises(ValueError):
                protocol.match(full, other)

    def test_public_failure_locates_late_pixel(self):
        task = next(t for t in pack.suite() if t.id == "CG-083")

        def worker(job, image):
            lines = []
            for i, expected in enumerate(task.expected[:4]):
                row = expected[:]
                if i == 3:
                    row[-1] += 1
                lines.append(" ".join(map(str, [len(row)] + row)))
            return {"status": "ok", "stdout": "\n".join(lines)}

        trial = {"reply": {"failure": None, "content": answer(task)}}
        with patch.object(evaluate, "docker", worker):
            attempt.grade(task, trial, IMAGE)
        self.assertNotIn("hidden", trial)
        feedback = attempt.body(task, "fixture", [trial])["messages"][-1]["content"]
        self.assertIn("final frame 3, pixel (x=11, y=9)", feedback)
        self.assertIn(
            f"Expected {task.expected[3][-1]}, received {task.expected[3][-1] + 1}",
            feedback,
        )
        self.assertNotIn(str(task.cases[5][0]), feedback)

    def test_private_grades_never_enter_feedback(self):
        task = pack.suite()[0]
        trial = {"reply": {"failure": None, "content": answer(task)}}
        worker = mock_worker([task], hidden_miss=True)
        with patch.object(evaluate, "docker", lambda job, image: worker(job)):
            attempt.grade(task, trial, IMAGE)
        self.assertEqual(trial["development"]["status"], "pass")
        self.assertEqual(trial["status"], "wrong_answer")
        feedback = attempt.body(task, "fixture", [trial])["messages"][-1]["content"]
        self.assertTrue(feedback.startswith("Review your solution"))
        self.assertNotIn("first difference", feedback)


class Oracles(TestCase):
    def test_earlier_and_fewer_hops_are_distinct_labels(self):
        # 0->1->2 arrives before 0->2 but both catch the same departure.
        grid = [0] * 49
        grid[1], grid[9], grid[2], grid[17] = 1, 1, 3, 4
        for fn in (planning.layers, planning.walks):
            self.assertEqual(list(fn(grid, 2))[4:8], [2, 2, 8, 2])

    def test_backbone_multiplicity_and_forced_edges(self):
        # All 7^5 labelled trees are optimal. Degree two means 0 occurs
        # exactly once in a length-five Prüfer sequence.
        for flags, expected in [(0, 7**5), (4, 5 * 6**4)]:
            for fn in (planning.spanning, planning.enumerate_trees):
                self.assertEqual(fn([1] * 49, flags), (6, expected, 0))

    def test_cyclic_rectangles_count_all_origins(self):
        for fn in (planning.rectangles, planning.summed):
            self.assertEqual(fn([7] * 49, 2), (0, 2401, 0, 0, 1, 1))
            self.assertEqual(fn([7] * 49, 6), (-1, 0))

    def test_inertia_carries_through_a_stop(self):
        steps = sequences.ridge_path(2, (2, 1), [[0] * 8] * 3, 4)
        prices = {a: c for a, c, _ in steps}
        self.assertEqual(prices[1] - prices[3], 13)

    def test_orientation_by_brute_force(self):
        obs = (
            (2, 0, 3, 1, 0, 1, 2, 0),
            (0, 3, 0, 3, 2, 0, 1, 1),
            (3, 2, 1, 0, 2, 0, 3, 1),
        )
        for flags in (0, 2, 4, 6):
            valid = []
            for path in itertools.product(range(8), repeat=3):
                order = list(range(4))
                total = 0
                for a, row in zip(path, obs):
                    order = [((a % 4) + (-j if a >= 4 else j)) % 4 for j in order]
                    total += row[a] + 5 * (a >= 4) + [0, 2, 4, 2][a % 4]
                    if flags & 2 and (order[1] - order[0]) % 4 == 3:
                        total += 7
                    if flags & 4:
                        total += [0, 4, 8, 4][order[0]]
                if order == list(range(4)):
                    valid.append((total, path))
            cost, path = min(valid)
            result = cost, sum(c == cost for c, _ in valid), *path
            self.assertEqual(sequences.recover(obs, flags, sequences.compose), result)
            self.assertEqual(
                sequences.forward(obs, flags, sequences.compose_map), result
            )
