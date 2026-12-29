"""Contract checks and end-to-end catalog plans using fixture-only evidence."""

from collections import Counter
from contextlib import redirect_stderr, redirect_stdout
import io
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from bench.tasks import fingerprint
from controller import __main__ as cli
from controller import catalog, collection, monitor, protocol, report, runner, scope
from controller.challenge import controls
from engineering import evaluate, transport
from controller.tests.test_challenge import record
from controller.tests.test_lab import answer, mock_reply, mock_worker
from controller.tests.test_core import fixture_receipt, IMAGE
from tools import operations
from controller.core import protocol as core


class Catalog(unittest.TestCase):
    def test_exact_union_and_filters(self):
        records = scope.metadata()
        all_ids = set()
        for profile in scope.RUNNABLE:
            for smoke in (False, True):
                selected = scope.projects("all", smoke, profile)
                field = "smoke_profiles" if smoke else "profiles"
                self.assertCountEqual([t.id for t in selected],
                                      [k for k, row in records.items() if profile in row[field]])
                if profile != "complete":
                    all_ids.update(t.id for t in selected)
        self.assertEqual(all_ids, set(records))
        self.assertEqual(Counter(t["difficulty"] for t in records.values()),
                         dict(intermediate=16, advanced=24, expert=24, challenge=24))
        self.assertEqual(scope.inventory("all", "complete")["trials"], 264)
        filtered = scope.inventory("vision", "complete", difficulty="expert")
        self.assertEqual(filtered["trials"], 18)
        self.assertTrue(all(row["goal"] and row["expected_result"] and row["framework_versions"]
                            for row in filtered["tasks"]))
        self.assertEqual(len(scope.projects("all", True, "complete", "expert")), 4)

    def test_bad_catalog_and_empty_intersection(self):
        with tempfile.TemporaryDirectory() as home:
            folder = Path(home) / "cpp"
            folder.mkdir()
            path = folder / "catalog.json"
            entry = scope.metadata()["cp31"]
            for rows in ([entry, entry], [dict(entry, goal="")], [dict(entry, framework_versions=[])],
                         [dict(entry, profiles=["bad"])], [dict(entry, difficulty="bad")]):
                path.write_text(json.dumps(dict(schema=1, domain="cpp", projects=rows)))
                with self.assertRaises(ValueError):
                    catalog.read(["cpp"], scope.RUNNABLE, Path(home))
        records = scope.metadata()
        records["py31"]["title"] = "wrong"
        with patch.object(scope, "metadata", return_value=records), self.assertRaises(ValueError):
            scope.projects("all")
        with self.assertRaises(ValueError):
            scope.projects("graphics", False, "challenge", "intermediate")
        with redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
            cli.parse(["list", "--difficulty", "expert", "--difficulty", "advanced"])

    def test_shared_control_disagreement(self):
        with patch.object(core, "verify", return_value=[]), patch.object(controls, "verify", side_effect=[
                [dict(id="CG-008", bad=1)], [dict(id="CG-008", bad=2)]]):
            with self.assertRaisesRegex(ValueError, "Conflicting receipts"):
                collection.verify(IMAGE, "complete")

    def test_unequal_domains_keep_equal_weight(self):
        tasks = [dict(id=str(i), domain="C++" if i < 9 else "Vision", count=28) for i in range(14)]
        rows = [dict(id=t["id"], direct=dict(solved=i < 9, status="pass" if i < 9 else "wrong_answer",
                     passed=28 if i < 9 else 0, total=28, generation_s=0, failed_cases=[] if i < 9 else [2]))
                for i, t in enumerate(tasks)]
        data = report.stage_stats(dict(protocol=dict(tasks=tasks)), rows, "direct")
        self.assertEqual((data["solved"], data["attempts"], data["score"]), (9, 14, 50))


class Planning(unittest.TestCase):
    def setUp(self):
        home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.dict(os.environ, {}, clear=True))
        self.enterContext(patch.object(protocol, "RUNS", home / "runs"))
        self.enterContext(patch.object(core, "RECEIPTS", home / "checks"))
        fixture_receipt()
        self.enterContext(patch.object(operations, "linux_engine"))
        self.enterContext(patch.object(evaluate, "image_id", return_value=IMAGE))
        self.enterContext(patch.object(transport, "request", side_effect=AssertionError("network")))
        self.enterContext(patch.object(controls, "verify", side_effect=lambda image, profile:
            [controls.validate(t, record(t)) for t in scope.CHALLENGES[profile].suite()]))
        self.base = ["run", "Fixture", "--profile", "complete", "--model", "fixture", "--context", "131072",
                     "--gpu", "off", "--base-url", "http://127.0.0.1:8080/v1", "--transport", "direct"]

    def test_schedule_and_scope_binding(self):
        full, folder, _ = protocol.plan(cli.parse(self.base))
        self.assertEqual(len(full["protocol"]["schedule"]), 264)
        args = cli.parse(self.base + ["--domain", "C++", "--difficulty", "Challenge"])
        m, path, _ = protocol.plan(args)
        ids = {t["id"] for t in m["protocol"]["tasks"]}
        self.assertEqual(len(ids), 9)
        self.assertEqual(m["protocol"]["schedule"], [r for r in full["protocol"]["schedule"] if r[0] in ids])
        self.assertNotEqual(path, folder)
        self.assertTrue(path.name.endswith("-cpp-challenge-projects"))
        self.assertFalse(protocol.RUNS.exists())
        with self.assertRaises(ValueError):
            protocol.compatible(full, m)
        wrong = dict(m["protocol"], difficulty="advanced")
        with self.assertRaises(ValueError):
            protocol.validate(dict(m, protocol=wrong, protocol_id=fingerprint(wrong)))

    def test_active_monitor_reuses_only_identical_manifest(self):
        m, folder, _ = protocol.plan(cli.parse(self.base + ["--smoke"]))
        folder.mkdir(parents=True)
        runner.prepare(folder, m, False)
        monitor._active_manifest.cache_clear()
        self.addCleanup(monitor._active_manifest.cache_clear)
        with patch.object(protocol, "validate", wraps=protocol.validate) as validate:
            self.assertEqual(monitor.snapshot(folder)["saved"], 0)
            self.assertEqual(monitor.snapshot(folder)["saved"], 0)
            self.assertEqual(validate.call_count, 1)
            rows = folder / "results.jsonl"
            rows.write_text(json.dumps(dict(id="unknown", trial=1)))
            with self.assertRaisesRegex(ValueError, "checkpoint order"):
                monitor.snapshot(folder)
            rows.write_text("")
            (folder / "manifest.json").write_text(json.dumps(dict(m, protocol_id="changed")))
            with self.assertRaisesRegex(ValueError, "Changed protocol"):
                monitor.snapshot(folder)
            self.assertEqual(validate.call_count, 2)

    def test_filtered_smoke_to_sealed_dashboard(self):
        args = cli.parse(self.base + ["--difficulty", "expert", "--smoke"])
        items = scope.projects("all", True, "complete", "expert")
        replies = {t.prompt(): mock_reply(answer(t)) for t in items}
        worker = mock_worker(items)
        with patch.object(transport, "sample", side_effect=lambda m, msgs: replies[msgs[0]["content"]]) as requests, \
             patch.object(runner.runtime, "advertised"), redirect_stdout(io.StringIO()), \
             patch.object(evaluate, "docker", side_effect=lambda packet, image: worker(packet)):
            runner.benchmark(args)
        self.assertEqual(requests.call_count, 4)
        folder = protocol.RUNS / "complete" / "Fixture-all-expert-smoke"
        data = json.loads((folder / "dashboard.json").read_text())
        self.assertEqual((data["difficulty"], data["pack"]), ("expert", "complete"))
        self.assertIn("Expert", (folder / "report.html").read_text())
        verified = monitor.snapshot(folder, details=True)
        self.assertTrue(verified["verified"])
        self.assertEqual(verified["saved"], 4)
        self.assertEqual(len(verified["domains"]), 4)

    def test_previous_release_with_telemetry_read_only(self):
        args = cli.parse(self.base + ["--telemetry", "--gpu", "auto"])
        args.profile = "challenge-3"
        m, _, _ = protocol.plan(args)
        m["protocol"].pop("generation_seeds")
        p = dict(m["protocol"], version=protocol.PREVIEW5, code=protocol.PREVIEW5_CODE,
                 pack_code=protocol.PREVIEW5_PACKS[args.profile])
        archived = dict(m, protocol=p, protocol_id=fingerprint(p))
        self.assertEqual(len(protocol.validate(archived, reading=True)), 20)
        with self.assertRaises(ValueError):
            protocol.validate(archived)
