"""Cross-check multi-stage contracts independently of model output or Docker."""

from collections import Counter
import itertools
from unittest import TestCase

from bench.tasks import fingerprint
from controller import __main__ as cli, pipelines, scope, threadcheck
from controller.challenge import controls
from controller.rounds import protocol
from controller.tests.test_challenge import record
from controller.tests.test_core import IMAGE
from controller.tests.test_lab import answer
from domains.cpp import scheduling
from domains.graphics import rendering
from domains.python import coding, legacy_pipeline, streaming
from domains.vision import imaging
from tools import comparison_report


class Inventory(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tasks = scope.projects("all", profile=pipelines.PACK)

    def test_inventory(self):
        items = self.tasks
        self.assertEqual({t.id for t in items}, pipelines.IDS)
        self.assertEqual(
            Counter(t.domain for t in items), dict.fromkeys(pipelines.DOMAINS.values(), 8)
        )
        self.assertFalse(set(scope.metadata("challenge-5")).intersection(pipelines.IDS))
        expected = [t for t in items if t.id.endswith("061")]
        self.assertEqual(scope.projects("all", True, pipelines.PACK), expected)
        self.assertEqual(len(expected), 4)
        self.assertEqual(scope.inventory("all", pipelines.PACK)["trials"], 32)
        self.assertEqual(
            len({tuple(s.skill for s in stages) for _, _, stages in pipelines.recipes()}), 32
        )
        self.assertEqual(len(pipelines.REPAIRS), 8)
        self.assertEqual(len({fingerprint(t.cases) for t in items}), 32)

    def test_blind_packets_and_independent_controls(self):
        for task in self.tasks:
            with self.subTest(id=task.id):
                self.assertEqual((len(task.cases), task.dev), (28, 4))
                self.assertEqual(len(task.editable), 4 if task.id in pipelines.THREADED else 3)
                self.assertEqual(task.parse(answer(task)), task.correct)
                self.assertNotIn(answer(task), task.prompt())
                self.assertIn("Return all editable files", task.prompt())
                if task.domain == "Vision":
                    self.assertIn("OpenCV (cv2)", task.prompt())
                for mode in task.modes:
                    job = task.packet(task.correct, range(4), mode)
                    self.assertEqual(set(job["files"]), set(task.base))
                    self.assertEqual(len(job["stdin"].splitlines()), 4)
                    self.assertEqual(
                        job["files"], task.packet(task.correct, range(4, 28), mode)["files"]
                    )
                controls.validate(task, record(task))
                bad = record(task)
                bad["resolve"] = bad["plan"]
                with self.assertRaisesRegex(ValueError, "distinct sets"):
                    controls.validate(task, bad)
                bad = record(task)
                bad["decode"] = {m: [1, 5] for m in task.modes}
                with self.assertRaisesRegex(ValueError, "pass development"):
                    controls.validate(task, bad)

    def test_exact_contracts_and_no_mutable_cache_leaks(self):
        for task in self.tasks:
            self.assertEqual(
                {tuple(r[2:5]) for r, in task.cases}, set(itertools.product((0, 1), repeat=3))
            )
            self.assertEqual(
                len(
                    {
                        fingerprint(s)
                        for s in [
                            task.correct,
                            {k: task.base[k] for k in task.editable},
                            *task.controls.values(),
                        ]
                    }
                ),
                6,
            )
            for (r,), result in zip(task.cases, task.expected):
                self.assertEqual(len(r), 5 + r[0] * r[1])
                factor = 4 if task.domain == "C++" else 2
                self.assertEqual(len(result), factor * r[0] * r[1] + 2)
                self.assertTrue(0 <= result[-1] < 1000000007)
        frozen = fingerprint(self.tasks[0].cases)
        copy = pipelines.suite()[0]
        copy.cases[0][0][0] = 999
        self.assertEqual(fingerprint(pipelines.suite()[0].cases), frozen)

    def test_driver_owns_thread_include(self):
        fixed = scope.projects("all", profile="challenge-6.1")
        self.assertEqual(threadcheck.tasks("challenge-6.1"), [t for t in fixed if t.id in pipelines.THREADED])
        for old, new in zip(self.tasks, fixed, strict=True):
            if old.id not in pipelines.THREADED:
                self.assertEqual(old, new)
                continue
            self.assertEqual((old.id, old.cases, old.expected), (new.id, new.cases, new.expected))
            self.assertNotIn("#include <thread>", old.base["main.cpp"])
            self.assertIn("#include <thread>", new.base["main.cpp"])
            for files in (new.base, new.correct, *new.controls.values()):
                self.assertNotIn("#include <thread>", files["inbox.hpp"])
        self.assertEqual(self.tasks, pipelines.suite())

    def test_historical_pipeline_identity(self):
        def version(profile):
            return protocol.settings("all", False, 131072, True, IMAGE, "3.11", profile)

        old, revised = map(version, ("challenge-6", "challenge-6.1"))
        self.assertEqual(old["code"], "b81fdffdbabfaaf7e9972683145d997c2bbdd0b0a02ff746d54bc5af699ddf30")
        self.assertEqual(old["pack_code"], "8656f2c664dbd08e5545db19a0bd9855d8244f869b2a5e0872b58cf548831991")
        self.assertTrue(revised["ranked"])
        for k in ("schedule", "generation_seeds", "round1", "round2"):
            self.assertEqual(old[k], revised[k])
        for k in ("tasks", "code", "pack_code"):
            self.assertNotEqual(old[k], revised[k])
        with self.assertRaises(ValueError):
            protocol.match(dict(protocol=old, protocol_id=fingerprint(old)),
                           dict(protocol=revised, protocol_id=fingerprint(revised)))

    def test_threadcheck_profiles(self):
        args = cli.parse(["threadcheck", "--profile", pipelines.PACK, "--native"])
        self.assertEqual(args.profile, pipelines.PACK)
        self.assertEqual(tuple(t.id for t in threadcheck.tasks(args.profile)), pipelines.THREADED)
        self.assertEqual(len(threadcheck.tasks()), 4)
        self.assertEqual(len(pipelines.THREADED), 8)
        with self.assertRaises(ValueError):
            threadcheck.tasks("challenge-5-pilot")
        for t in threadcheck.tasks(args.profile):
            job = threadcheck.packet(t, t.correct)
            self.assertIn("std::jthread", job["files"]["main.cpp"])
            self.assertIn("-fsanitize=thread", job["files"]["CMakeLists.txt"])

    def test_scopes_and_scoring(self):
        def settings(profile, domain="all", smoke=False):
            return protocol.settings(domain, smoke, 131072, False, IMAGE, "3.11", profile)

        full = settings(pipelines.PACK)
        old = settings("challenge-5")
        self.assertTrue(full["ranked"])
        self.assertEqual(full["primary"], "round1")
        self.assertNotEqual(full["code"], old["code"])
        self.assertEqual(full["round1"], old["round1"])
        self.assertEqual(full["round2"], old["round2"])
        self.assertNotEqual(full["pack_code"], old["pack_code"])
        for p in (settings(pipelines.PACK, "cpp"), settings(pipelines.PACK, smoke=True)):
            self.assertFalse(p["ranked"])
            m = dict(protocol=p, protocol_id=fingerprint(p))
            with self.assertRaises(ValueError):
                protocol.match(m, m)
        runs = [
            dict(pack=pipelines.PACK, overall=dict(round1=a, final=b, projects=32))
            for a, b in [(11, 14), (10, 22)]
        ]
        self.assertIn("A solved the most projects at 11/32", comparison_report.takeaway(runs))


class Anchors(TestCase):
    def test_savepoint_development_exposes_midpoint_heuristic(self):
        task = next(t for t in pipelines.suite() if t.id == "PY-062")
        (row,) = task.cases[task.dev - 1]
        h, w, a, b, c = row[:5]
        self.assertEqual((h, w, a, b, c), (5, 5, 0, 0, 0))
        x = [row[i : i + w] for i in range(5, len(row), w)]
        resolved = streaming.optimal(streaming.journal(x, False), False)
        self.assertEqual(legacy_pipeline.tiles(resolved, False), [28, 1])
        self.assertEqual(coding.cuts_bottom(resolved, False), [23, 1])
        self.assertEqual(task.expected[task.dev - 1][-2:], [23, 1])

    def test_stream_minimum_copy(self):
        # A spurious length-one copy ties the correct final literal.
        for f in (coding.stream, coding.stream_forward):
            self.assertEqual(f([[0, 0, 1, 0, 0, 1, 1]], False), [30, 1])
            self.assertEqual(f([[2, 2, 2, 2]], True), [14, 1])
            self.assertEqual(f([[2, 2, 2, 2]], False), [19, 2])

    def test_independent_planners(self):
        for stage in coding.PLANS:
            for a, b, c in itertools.product((0, 1, 15), repeat=3):
                x = [[a, b, c], [c, a, b], [b, c, a]]
                for flag in (True, False):
                    self.assertEqual(stage.oracle(x, flag), stage.alternate(x, flag))
        self.assertEqual(coding.bands([[0, 0, 0]], False), [5, 3])
        self.assertEqual(coding.bands([[0, 0, 0]], True), [8, 3])
        self.assertEqual(coding.cuts([[1, 1, 1]], True), [7, 1])
        self.assertEqual(coding.rails([[0, 0, 0]], False), [0, 1])
        for stage in coding.PLANS:
            # Exercise modular reduction on many equally cheap paths.
            grid = [[0] * 10 for _ in range(18)]
            self.assertEqual(stage.oracle(grid, True), stage.alternate(grid, True))

    def test_permutation_against_enumeration(self):
        for row in ([1, 1, 1, 1], [9, 0, 4, 0], [12, 7, 15, 3, 7]):
            for mode in (False, True):
                candidates = itertools.permutations(range(len(row)))
                if mode:
                    candidates = (p for p in candidates if all(i != j for i, j in enumerate(p)))
                target = min(
                    (sum(abs(row[i] - j) + (i + j) % 3 for i, j in enumerate(p)), p)
                    for p in candidates
                )[1]
                self.assertEqual(scheduling.assign([row], mode), [list(target)])

    def test_rolling_back_duplicate_edges(self):
        x = [[0, 0, 0], [0, 12, 12], [13, 13, 13]]
        for mode in (False, True):
            self.assertEqual(streaming.components(x, mode), streaming.components_dsu(x, mode))
        self.assertEqual(streaming.components(x, False)[-1], [1, 1, 1])

    def test_cut_and_borders(self):
        x = [[0, 15, 0], [0, 15, 0], [0, 15, 0], [5, 6, 7]]
        self.assertEqual(rendering.history(x, True)[-1], x[-1])
        self.assertNotEqual(rendering.history(x, False)[-1], x[-1])
        grid = [[13, 0, 0], [0, 7, 0], [0, 0, 6]]
        self.assertEqual(imaging.flood(grid, True), [[3, 0, 0], [0, 3, 0], [0, 0, 3]])
        self.assertEqual(imaging.flood(grid, False), [[1, 0, 0], [0, 0, 0], [0, 0, 0]])
        self.assertEqual(imaging.holes([[8, 9, 10], [9, 0, 9], [9, 8, 15]], False)[1][1], 8)
