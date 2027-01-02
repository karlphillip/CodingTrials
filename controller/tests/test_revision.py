"""Calibration, independent small oracles, and sanitizer dispatch."""

from collections import Counter
import contextlib
import io
from itertools import permutations
from pathlib import Path
from unittest import TestCase
from unittest.mock import patch

from bench.tasks import fingerprint
from controller import revision, scope, stress, threadcheck as tc
from controller.challenge import controls
from controller.rounds import protocol, records, report
from controller.tests.test_challenge import record
from controller.tests.test_composition import IMAGE
from controller.tests.test_lab import answer
from domains.cpp import race_checks
from domains.python import offline
from engineering import evaluate


class Pilot(TestCase):
    def test_inventory_and_controls(self):
        suite = scope.projects("all", profile=revision.PACK)
        self.assertEqual(len(suite), 16)
        self.assertEqual(
            Counter(t.domain for t in suite),
            {"C++": 4, "Vision": 4, "Python": 4, "Graphics": 4},
        )
        self.assertTrue(stress.IDS.isdisjoint(revision.IDS))
        self.assertEqual({t.id for t in suite}, revision.IDS)
        self.assertEqual(
            {t.id for t in revision.suite(True)},
            {t.id for t in suite if t.id.endswith("095")},
        )
        for t in suite:
            with self.subTest(t.id):
                self.assertEqual(
                    (len(t.editable), len(t.cases), len(t.expected), t.dev),
                    (1, 28, 28, 4),
                )
                self.assertEqual(len(set(map(str, t.cases))), 28)
                self.assertEqual({r[2] for r, in t.cases[4:] if r[1]}, set(range(8)))
                self.assertEqual(t.parse(answer(t)), t.correct)
                self.assertEqual(
                    len({fingerprint(v) for v in [t.correct, *t.controls.values()]}), 5
                )
                self.assertNotIn(t.correct[t.editable[0]], t.prompt())
                if t.lang == "cpp":
                    self.assertIn("sdk.hpp", t.base)
                    self.assertNotIn("sdk.hpp", t.editable)
                controls.validate(t, record(t))
                bad = record(t)
                bad["policy1"] = bad["policy2"]
                with self.assertRaisesRegex(ValueError, "distinct sets"):
                    controls.validate(t, bad)

    def test_clarifications_change_only_two_statements(self):
        before = revision.suite()
        after = scope.projects("all", profile=revision.Clarified.PACK)
        self.assertEqual(len(after), 16)
        changed = {}
        for original, updated in zip(before, after, strict=True):
            with self.subTest(original.id):
                if original.prompt() != updated.prompt():
                    changed[original.id] = updated.prompt()
                self.assertEqual(vars(original), dict(vars(updated), statement=original.statement))
                controls.validate(updated, record(updated))
        self.assertEqual(set(changed), {"CG-097", "CV-097"})
        self.assertIn("49 taps", changed["CG-097"])
        self.assertIn("including corners", changed["CG-097"])
        self.assertIn("|L[y,x] - R[y,x-d]|", changed["CV-097"])
        self.assertIn("|R[y,x] - L[y,x+d]|", changed["CV-097"])
        self.assertIn("right winner at (x-d,y)", changed["CV-097"])
        self.assertEqual([t.prompt() for t in revision.suite()], [t.prompt() for t in before])
        self.assertEqual(
            [t.prompt() for t in scope.projects("all", True, revision.Clarified.PACK)],
            [t.prompt() for t in revision.suite(True)],
        )

    def test_historical_pilot_and_match(self):
        def plan(pack):
            spec = protocol.settings("all", False, 131072, True, IMAGE, "3.12.3", pack)
            return {"protocol": spec, "protocol_id": fingerprint(spec)}

        original = plan(stress.PACK)
        self.assertEqual(
            original["protocol_id"],
            "21045fe997e5401561e1a664e1a476c3fdb59021860e2f39f099cf899e3d0ef1",
        )
        revised = plan(revision.PACK)
        self.assertEqual(
            revised["protocol_id"],
            "e64b27a02508a47ca2411f36b7cc63fbe6ad8faf0d6ef6c43026ab628534970d",
        )
        clarified = plan(revision.Clarified.PACK)
        self.assertFalse(clarified["protocol"]["ranked"])
        for field in ("schedule", "round1", "round2", "generation_seeds"):
            self.assertEqual(clarified["protocol"][field], revised["protocol"][field])
        protocol.match(clarified, clarified)
        for previous in (original, revised):
            with self.assertRaisesRegex(ValueError, "identical full two-round protocol"):
                protocol.match(clarified, previous)
        self.assertFalse(revised["protocol"]["ranked"])
        self.assertEqual(revised["protocol"]["round1"]["timeout_s"], 360)
        self.assertEqual(revised["protocol"]["round2"]["deadline_s"], 300)
        protocol.match(revised, revised)
        with self.assertRaises(ValueError):
            protocol.match(revised, original)

    def test_contention_and_removal_of_locks(self):
        for pack in (stress, revision, revision.Clarified):
            tasks = tc.tasks(pack.PACK)
            self.assertEqual(tuple(t.id for t in tasks), pack.THREADED)
            for t in tasks:
                with self.subTest(t.id):
                    pristine = t.base["main.cpp"]
                    positive = tc.packet(t, t.correct)
                    mutant = tc.negative_packet(t)
                    self.assertIn("std::barrier", positive["files"]["main.cpp"])
                    self.assertIn(
                        positive["files"]["main.cpp"], mutant["files"]["main.cpp"]
                    )
                    self.assertEqual(positive["stdin"], mutant["stdin"])
                    self.assertIn("std::mutex", positive["files"]["service.hpp"])
                    self.assertNotIn("std::mutex", mutant["files"]["service.hpp"])
                    self.assertEqual(t.base["main.cpp"], pristine)
                    self.assertEqual(
                        pristine == positive["files"]["main.cpp"], pack is not stress
                    )
        with self.assertRaises(ValueError):
            race_checks.instrument("CP-091", "missing")

    def test_missing_race_is_failure(self):
        t = tc.tasks(revision.PACK)[0]
        for result in [
            dict(status="ok", exit_code=0),
            dict(status="run_error", exit_code=66, details="FATAL: unexpected mapping"),
            dict(status="run_error", exit_code=139, details="segmentation fault"),
        ]:
            with self.assertRaisesRegex(ValueError, t.id):
                tc.check_contention(t, lambda job: result)

    def test_replay_checks_mutant_in_worker_before_both_references_and_saved_submission(
        self,
    ):
        for pack in (stress, revision, revision.Clarified):
            t = tc.tasks(pack.PACK)[0]
            m = dict(
                protocol=dict(image=IMAGE, pack=pack.PACK, smoke=False, domain="cpp")
            )
            item = dict(
                id=t.id, attempts=[dict(status="pass", reply=dict(content=answer(t)))]
            )
            jobs = []

            def run(job, image):
                jobs.append(job)
                self.assertEqual(image, IMAGE)
                if len(jobs) <= 2:
                    return dict(
                        status="run_error",
                        exit_code=66,
                        details="WARNING: ThreadSanitizer: data race",
                    )
                out = "".join(
                    " ".join(map(str, [len(row), *row])) + "\n" for row in t.expected
                )
                return dict(status="ok", stdout=out, exit_code=0)

            with (
                patch.object(tc, "tasks", return_value=[t]),
                patch.object(evaluate, "image_id", return_value=IMAGE),
                patch.object(tc.collection, "verify"),
                patch.object(report, "load", return_value=(m, [], {})),
                patch.object(records, "checkpoints", return_value=[item]),
                patch.object(evaluate, "docker", side_effect=run),
                patch.object(tc.subprocess, "run") as host,
                contextlib.redirect_stdout(io.StringIO()),
            ):
                tc.isolated(Path("fixture"), 1, pack.PACK)
                host.assert_not_called()
            self.assertEqual(len(jobs), 5)
            self.assertNotIn("std::mutex", jobs[1]["files"]["service.hpp"])
            self.assertEqual(
                jobs[2]["files"]["main.cpp"], jobs[-1]["files"]["main.cpp"]
            )
            self.assertIn("std::barrier", jobs[-1]["files"]["main.cpp"])


class IndependentChecks(TestCase):
    # Trusted repository constants only. Neither paths nor submissions are inputs.
    def check_both(self, sources, n, data, flags, expected):
        for source in sources:
            local = {}
            exec(source, local)
            self.assertEqual(list(local["evaluate"](n, data, flags)), list(expected))

    def test_component_conflicts(self):
        edges = [(0, 1, 0, 0, 2), (1, 0, 1, 1, 2), (2, 2, 1, 0, 1)]
        for flags in range(8):
            rows = []
            for t in range(3):
                active = t < 2 or flags & 3 == 3
                conflict = active and t >= 1 and flags & 5 != 5
                loop = t == 0 or (t == 1 and flags & 3 == 3)
                broken = 2 * conflict + loop
                square = 5 if active else 3
                if flags & 6 == 6:
                    square -= 4 * conflict + loop
                rows.extend([3 - int(active), broken, square])
            self.check_both((offline.PARITY_A, offline.PARITY_B), 3, edges, flags, rows)

    def test_permutation_oracle_and_impossible_case(self):
        costs = [[(i + 2 * j) % 5 for j in range(6)] for i in range(6)]
        ban = [2, 2, 1, 4, 0]
        for flags in range(8):
            routes = []
            for p in permutations(range(5)):
                if any(ban[x] == t for t, x in enumerate(p)):
                    continue
                if flags & 3 == 3 and any(p.index(i) < p.index(i - 1) for i in (1, 4)):
                    continue
                total = sum(costs[i][j] for i, j in zip((5,) + p, p))
                if flags & 5 == 5:
                    total += 2 * sum(abs(i - j) for i, j in enumerate(p))
                if flags & 6 == 6:
                    total += costs[p[-1]][5]
                routes.append((total, p))
            cost, p = min(routes)
            self.check_both(
                (offline.TOUR_A, offline.TOUR_B),
                5,
                (costs, ban),
                flags,
                [cost, sum(v == cost for v, _ in routes), *p],
            )
        self.check_both(
            (offline.TOUR_A, offline.TOUR_B), 2, (costs, [0, 0]), 0, [-1, 0]
        )

    def test_versions_and_reassignment(self):
        versions = [(0, 2, 3, 7), (1, 5, 1, 3), (1, 1, 2, 4), (0, 9, 1, 0)]
        for flags in range(8):
            all_values = [[]]
            expected = []
            for i, (p, x, m, k) in enumerate(versions, 1):
                if flags & 3 == 3:
                    x = 65535 - x
                if flags & 5 == 5 and i % 2:
                    m *= 2
                values = sorted(all_values[p] + [x] * m, reverse=flags & 6 == 6)
                all_values.append(values)
                v = values[k % len(values)]
                expected.extend([v, sum(abs(v - w) for w in values)])
            self.check_both(
                (offline.VERSIONS_A, offline.VERSIONS_B), 4, versions, flags, expected
            )
        for f, expected in [(0, [1, 3, -1]), (6, [1, 3, 12])]:
            self.check_both(
                (offline.FLEET_A, offline.FLEET_B),
                3,
                [[1, 2, -1], [1, -1, -1], [-1, -1, -1]],
                f,
                expected,
            )
