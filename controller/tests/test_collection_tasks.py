"""Offline checks for Challenge 5. No model responses are executed."""

from collections import Counter
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
from pathlib import Path
import unittest
from unittest.mock import patch

from bench.tasks import fingerprint
from controller import __main__ as cli
from controller import collection_tasks as full, scope, threadcheck
from controller.challenge import controls
from controller.rounds import protocol, records, report
from controller.tests.test_challenge import record
from controller.tests.test_core import IMAGE
from controller.tests.test_lab import answer
from domains.python import joins, patch as patches, roster, sheet
from domains.vision import tiles
from engineering import evaluate
from tools import comparison_report


class Collection(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.projects = scope.projects("all", profile=full.PACK)

    def test_inventory_and_separation(self):
        items = self.projects
        expected = {
            f"{prefix}-{k:03}" for prefix in ("CP", "CG", "PY", "CV") for k in range(53, 61)
        }
        self.assertEqual(len(items), 32)
        self.assertEqual({t.id for t in items}, expected)
        self.assertEqual(Counter(t.difficulty for t in items), {"Expert": 8, "Challenge": 24})
        self.assertEqual(len(scope.projects("all", True, full.PACK)), 4)
        self.assertEqual(
            scope.projects("cpp", profile=full.PACK), [t for t in items if t.domain == "C++"]
        )
        self.assertEqual(
            scope.projects("all", profile=full.Calibration.PACK),
            [t for t in items if t.id in full.Calibration.IDS],
        )
        self.assertEqual(len(full.Calibration.IDS), 8)
        self.assertFalse(expected.intersection(scope.metadata("challenge-5-pilot")))
        with redirect_stderr(StringIO()), self.assertRaises(SystemExit):
            cli.parse(["run", "legacy", "--profile", full.PACK])

    def test_packets_and_controls(self):
        for t in self.projects:
            with self.subTest(id=t.id):
                self.assertEqual((len(t.cases), t.dev, len(t.expected)), (28, 4, 28))
                self.assertEqual(len(set(map(fingerprint, t.cases))), 28)
                self.assertEqual(t.parse(answer(t)), t.correct)
                self.assertNotIn(answer(t), t.prompt())
                if t.domain == "Vision":
                    self.assertIn("OpenCV (cv2)", t.prompt())
                self.assertEqual(len(t.controls), 4)
                self.assertIn("alternate", t.controls)
                controls.validate(t, record(t))
                fault, other, _ = [n for n in t.controls if n != "alternate"]
                duplicate = record(t)
                duplicate[other] = duplicate[fault]
                with self.assertRaisesRegex(ValueError, "distinct sets"):
                    controls.validate(t, duplicate)
                for bad in ([], [0, 25]):
                    r = record(t)
                    r[fault] = {m: bad for m in t.modes}
                    with self.assertRaises(ValueError):
                        controls.validate(t, r)

    def test_profile_binding_and_match(self):
        def settings(profile, domain="all", smoke=False):
            return protocol.settings(domain, smoke, 131072, False, IMAGE, "3.11", profile)

        p = settings(full.PACK)
        self.assertEqual(
            p["code"], "1e8905531de00b72d7c4fc1fbf4d4f9a3d40a90f12a85ea3f01dd53860ffd081"
        )
        self.assertEqual(p["pack_code"], controls.code_id(full.PACK))
        self.assertEqual(p["pack_code"], "a7c9df08ac7eef4694a7abc7b42ea00b42677f6cd30ce3045e2ae6e6c8232802")
        self.assertEqual(p["primary"], "round1")
        self.assertTrue(p["ranked"])
        self.assertEqual(len(p["schedule"]), 32)
        self.assertEqual({k for k, _ in p["schedule"]}, {t.id for t in self.projects})
        self.assertTrue(all(t["contract"]["version"] == 1 for t in p["tasks"]))
        pilot = settings("challenge-5-pilot")
        for field in ("round1", "round2", "temperature", "repeats"):
            self.assertEqual(p[field], pilot[field])
        cal = settings(full.Calibration.PACK)
        self.assertNotEqual(cal["pack_code"], p["pack_code"])
        self.assertFalse(cal["ranked"])
        for taskset in (p, cal):
            m = dict(protocol=taskset, protocol_id=fingerprint(taskset))
            protocol.match(m, m)
            with self.assertRaises(ValueError):
                protocol.match(m, dict(protocol_id=fingerprint(pilot)))
        for q in (settings(full.PACK, "cpp"), settings(full.PACK, smoke=True)):
            self.assertFalse(q["ranked"])
            m = dict(protocol=q, protocol_id=fingerprint(q))
            with self.assertRaises(ValueError):
                protocol.match(m, m)

    def test_independent_examples(self):
        # Greedily choosing person zero would make the second shift impossible.
        self.assertEqual(roster.oracle([1, 2, 3, 0, 0, 2, 9, 9, 1, 0, 1, 4, 5, 6]), [3, 1, 1, 0])
        self.assertEqual(patches.oracle([1, 1, 5, 4, 4, 4, 4, 4]), [4])
        self.assertEqual(
            joins.oracle([2, 0, 1, 3, 1, 2, 4, 2, 0, 3]),
            [0, 1, 0, 1, 1, 2, 0, 1, 1, -1, 1, 2, 0, 0, 0],
        )
        # A dormant self-reference becomes active on a condition edit.
        values = sheet.oracle([3, 1, 0, 1, 2, 1, 0, 1, 0, 0, 0, 0, 0, 0, 0])
        self.assertEqual(values[7:14], [3, 1, -1, 0, 0, 0, 0])
        self.assertEqual(values[14:], [3, 0, 0, 0, 0, 0, 0])
        self.assertEqual(
            tiles.oracle([3, 3, 0, 1, 0, 0, 1, 1, 1, 2, 1, 1]),
            [1, 0, 0, 2, 1, 1, 8, 2, 1, 1, 1, 1, 1, 4],
        )

    def test_primary_score(self):
        runs = [
            dict(pack=full.PACK, overall=dict(round1=a, final=b, projects=32))
            for a, b in [(11, 14), (10, 22)]
        ]
        takeaway = comparison_report.takeaway(runs)
        self.assertIn("A solved the most projects at 11/32", takeaway)
        self.assertIn("A 14/32, B 22/32", takeaway)


class ThreadValidation(unittest.TestCase):
    def test_modes_and_detection(self):
        with redirect_stderr(StringIO()), self.assertRaises(SystemExit):
            cli.parse(["threadcheck", "--native", "--replay", "folder"])
        race = "WARNING: ThreadSanitizer: data race"
        for status, code, details in (
            ("ok", 0, race),
            ("run_error", 66, "ThreadSanitizer: unexpected memory mapping"),
            ("run_error", 139, race),
            ("run_timeout", 66, race),
        ):
            with self.assertRaises(ValueError):
                threadcheck.verify_detector(dict(status=status, exit_code=code, details=details))
        with redirect_stdout(StringIO()):
            threadcheck.verify_detector(dict(status="run_error", exit_code=66, details=race))
        items = threadcheck.tasks()
        self.assertEqual(tuple(t.id for t in items), full.THREADED)
        for t in items:
            job = threadcheck.packet(t, t.correct)
            self.assertEqual(job["mode"], "release")
            self.assertIn("-fsanitize=thread", job["files"]["CMakeLists.txt"])
            self.assertIn("-Wl,--wrap=__tsan_init", job["files"]["CMakeLists.txt"])
            self.assertNotIn("CMakeLists.txt", t.base)
            self.assertIn("std::jthread", t.prompt() + answer(t))

    def test_worker_failure_includes_the_final_error_after_retries(self):
        task = threadcheck.tasks()[0]
        log = StringIO()
        result = dict(
            status="run_error",
            exit_code=139,
            details="TSan startup retries: 10 mapping, 1 SIGSEGV\n"
            "Instrumented process stopped by signal 11 after TSan initialization.\n"
            "\x1b[31m" + "x" * 2000,
            stdout="private trace output",
        )
        with redirect_stdout(log), self.assertRaises(ValueError) as caught:
            threadcheck.validate(task, "alternate", result)
        self.assertIn("10 mapping, 1 SIGSEGV", log.getvalue())
        error = str(caught.exception)
        self.assertIn("CP-053 alternate", error)
        self.assertIn("run_error, exit 139", error)
        self.assertIn("signal 11 after TSan initialization", error)
        self.assertNotIn("private trace output", error)
        self.assertNotIn("\x1b", error)
        self.assertLess(len(error), 1300)

    def test_sanitizer_report_or_trace_disagreement_cannot_pass(self):
        task = threadcheck.tasks()[0]
        rows = [f"{len(r)} " + " ".join(map(str, r)) for r in task.expected]
        result = dict(status="ok", exit_code=0, stdout="\n".join(rows))
        threadcheck.validate(task, "alternate", result)
        result["details"] = "WARNING: ThreadSanitizer: data race"
        with self.assertRaisesRegex(ValueError, "sanitizer_report"):
            threadcheck.validate(task, "alternate", result)
        result["details"] = ""
        result["stdout"] = "0\n" + "\n".join(rows[1:])
        with self.assertRaisesRegex(ValueError, "1 of 28 traces disagreed"):
            threadcheck.validate(task, "alternate", result)

    def test_replay_is_worker_only_and_requires_original_image(self):
        t = threadcheck.tasks()[0]
        m = dict(protocol=dict(image=IMAGE, pack=full.PACK, smoke=False, domain="cpp"))
        item = dict(id=t.id, attempts=[dict(status="pass", reply=dict(content=answer(t)))])
        path = Path("fixture")
        self.enterContext(patch.object(evaluate, "image_id", return_value=IMAGE))
        self.enterContext(patch.object(threadcheck.collection, "verify"))
        self.enterContext(patch.object(report, "load", return_value=(m, [], {})))
        self.enterContext(patch.object(records, "checkpoints", return_value=[item]))
        self.enterContext(patch.object(threadcheck, "tasks", return_value=[t]))
        host = self.enterContext(patch.object(threadcheck.subprocess, "run"))
        worker = self.enterContext(
            patch.object(
                evaluate,
                "docker",
                return_value=dict(
                    status="run_error", exit_code=66, details="WARNING: ThreadSanitizer: data race"
                ),
            )
        )

        def check(task, src, runner, label):
            runner(threadcheck.packet(task, src))

        with patch.object(threadcheck, "check", side_effect=check) as checked, redirect_stdout(
            StringIO()
        ):
            threadcheck.isolated(path, 1)
            self.assertEqual(
                [x.args[3] for x in checked.call_args_list], ["primary", "alternate", "replay"]
            )
        self.assertEqual(worker.call_count, 4)
        m["protocol"]["image"] = "changed"
        with self.assertRaises(ValueError):
            threadcheck.isolated(path, 1)
        self.assertEqual(worker.call_count, 4)
        host.assert_not_called()
