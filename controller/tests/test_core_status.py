"""Offline v3 monitoring. Only fixtures generate replies or simulate a worker."""

import io
import json
import shutil
import subprocess
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

import codingtrials
from bench.score import write_json
from bench.tasks import DOMAINS, fingerprint
from engineering import evaluate, run, transport
from controller.tests.test_lab import answer, mock_reply, mock_worker
from controller.tests.test_core import IMAGE
from tools import operations
from controller.core import cli, protocol, results, runner, status
from controller.core.catalog import suite


class Status(unittest.TestCase):
    def setUp(self):
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.object(protocol, "RUNS", self.home))
        self.tasks = suite(True)
        args = cli.parser(Path).parse_args(["run", "Test", "--model", "fixture", "--context",
                                            "131072", "--gpu", "off", "--smoke"])
        args.windows = False
        info = [dict(protocol.descriptor(t), baseline_failed=[1, 5, 18]) for t in self.tasks]
        self.m = protocol.manifest(args, self.tasks, info, IMAGE)
        self.order = run.schedule(self.m)
        self.folder = self.home / "Test-smoke"

    def start(self):
        (self.folder / "sessions").mkdir(parents=True)
        write_json(self.folder / "manifest.json", self.m)
        run.save_rows(self.folder, [])
        self.stamp()

    def stamp(self, key="001", state="active", rows=0, initial=0, elapsed=0, age=0, samples=()):
        now = datetime.now(timezone.utc) - timedelta(seconds=age)
        obj = dict(state=state, rows=rows, initial_rows=initial, active_s=elapsed,
                   at_utc=now.isoformat(), gpu=dict(device="0", samples=samples, reason=None))
        write_json(self.folder / "sessions" / (key + ".json"), obj)

    def save(self, *rows):
        run.save_rows(self.folder, [dict(r, row_digest=fingerprint(r)) for r in rows])

    def row(self, n, repair=False, solved=True):
        task, trial = self.order[n]
        request = dict(generation_s=2, completion_tokens=40)
        requests = {"direct": request}
        if repair:
            requests["repair"] = dict(generation_s=1, completion_tokens=5)
        direct = dict(solved=False, status="wrong_answer") if repair else dict(solved=True, status="pass")
        return dict(id=task, trial=trial, requests=requests, direct=direct,
                    selected="repair" if solved and repair else "direct",
                    assisted=dict(solved=True, status="pass") if solved else direct)

    def command(self, *args, exit_code=0):
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err), \
             patch.object(operations, "discover", side_effect=AssertionError), \
             patch.object(transport, "sample", side_effect=AssertionError), \
             patch.object(evaluate, "docker", side_effect=AssertionError), \
             patch.object(evaluate, "image_id", side_effect=AssertionError):
            code = codingtrials.main(["v3", "status", *args])
        self.assertEqual(code, exit_code, err.getvalue())
        return err.getvalue() if exit_code else out.getvalue()

    def test_release_pin_is_exact(self):
        original = "1da336e60bdd14784d25768008ab59f9628f13bca4546a305d16bb35dfffbe33"
        self.assertEqual(protocol.code_id(), original)
        self.assertNotEqual(protocol.source_id(), original)
        # A separate edit cannot inherit the compatibility of this CLI revision.
        with patch.object(evaluate, "code_id", return_value="b" * 64):
            self.assertNotEqual(protocol.code_id(), original)
            self.assertEqual(protocol.source_id(), protocol.code_id())

    def test_no_runs_zero_rows_and_missing_tokens(self):
        self.assertIn("No v3 sessions", self.command(exit_code=2))
        self.start()
        self.assertIn("00:00:00", self.command())
        data = json.loads(self.command("--json"))
        self.assertEqual((data["completed"], data["total"]), (0, 4))
        self.assertEqual(list(data["domains"]), list(DOMAINS))
        self.assertIsNone(data["session_s_per_trial"])
        self.assertIsNone(data["gpu"]["peak_mib"])
        self.assertIn("--interval", self.command("--interval", "0", exit_code=2))
        row = self.row(0)
        del row["requests"]["direct"]["completion_tokens"]
        self.save(row)
        self.stamp(rows=1, elapsed=9)
        data = json.loads(self.command("--json"))
        self.assertIsNone(data["completion_tokens"])
        self.assertIsNone(data["tokens_per_request_s"])

    def test_resumed_rates_and_costs_are_read_only(self):
        self.start()
        self.save(self.row(0), self.row(1, True), self.row(2, True, False))
        self.stamp(state="interrupted", rows=1, elapsed=100, samples=[[90, 100, 128]])
        self.stamp("002", rows=3, initial=1, elapsed=20, samples=[[17, 90, 128]])
        def files():
            return {p: p.read_bytes() for p in self.folder.rglob("*") if p.is_file()}
        before = files()
        data = json.loads(self.command("--json"))
        self.assertEqual(data["session"], "002")
        self.assertEqual(data["active_s"], 120)
        self.assertEqual(data["eta_s_at_update"], 10)
        finish = datetime.fromisoformat(data["estimated_finish_utc"])
        self.assertAlmostEqual((finish - datetime.fromisoformat(data["updated_utc"])).total_seconds(),
                               10, delta=1)
        self.assertEqual(data["next_trial"], list(self.order[3]))
        self.assertEqual(data["overall"], dict(trials=3, direct=1, assisted=2))
        self.assertEqual(data["repairs"], dict(attempted=2, accepted=1, fixed=1))
        self.assertEqual(data["failures"]["assisted"], {"wrong_answer": 1})
        self.assertEqual((data["requests"], data["completion_tokens"], data["request_s"]), (5, 130, 8))
        self.assertEqual(data["tokens_per_request_s"], 16.25)
        self.assertEqual((data["gpu"]["peak_mib"], data["gpu"]["last_mib"]), (100, 90))
        self.assertEqual(files(), before)

    def test_single_active_and_ambiguous_runs(self):
        self.start()
        other = self.home / "Other run"
        shutil.copytree(self.folder, other)
        self.assertIn("Several runs", self.command(exit_code=2))
        self.stamp(state="interrupted")
        self.assertEqual(status.choose_folder(self.home), other)
        self.assertIn("INTERRUPTED", self.command(str(self.folder), "--watch"))
        self.stamp()
        self.assertIn("ACTIVE", self.command(str(other)))

    def test_watch_follows_same_folder_and_exits_on_interrupt(self):
        self.start()
        def advance(period):
            self.assertEqual(period, 3)
            shutil.copytree(self.folder, self.home / "Another")
            self.save(self.row(0))
            self.stamp(state="interrupted", rows=1, elapsed=42)
        with patch.object(status.time, "sleep", side_effect=advance) as sleep:
            output = self.command("--watch", "--interval", "3", "--json")
        sleep.assert_called_once()
        self.assertNotIn("\x1b", output)
        self.assertEqual([json.loads(s)["state"] for s in output.splitlines()], ["active", "interrupted"])

    def test_ctrl_c_stops_monitor_only(self):
        self.start()
        with patch.object(status.time, "sleep", side_effect=KeyboardInterrupt):
            self.assertIn("ACTIVE", self.command("--watch"))
        self.assertIn("ACTIVE", self.command())

    def test_resumed_session_no_new_trials_has_no_eta(self):
        self.start()
        self.save(self.row(0))
        self.stamp(state="interrupted", rows=1, elapsed=100)
        self.stamp("002", rows=1, initial=1)
        data = json.loads(self.command("--json"))
        self.assertEqual(data["completed"], 1)
        self.assertEqual(data["active_s"], 100)
        self.assertIsNone(data["session_s_per_trial"])
        self.assertIsNone(data["estimated_finish_utc"])

    def test_checkpoint_window_stale_warning_and_corruption(self):
        self.start()
        self.save(self.row(0))
        with patch.object(status.time, "sleep", side_effect=lambda _: self.stamp(rows=1, elapsed=90, age=901)):
            data = json.loads(self.command("--json"))
        self.assertTrue(data["stale"])
        self.assertIsNone(data["eta_s_at_update"])
        self.save(self.row(1))
        self.assertIn("order", self.command(exit_code=2))
        row = self.row(0)
        run.save_rows(self.folder, [dict(row, row_digest="changed")])
        self.assertIn("Changed trial", self.command(exit_code=2))
        self.stamp(rows=2)
        with patch.object(status.time, "sleep"):
            self.assertIn("disagree", self.command(exit_code=2))

    def test_gpu_fallback_partial_reading_and_disabled_mode(self):
        with patch.object(status.shutil, "which", return_value=None):
            self.assertIsNone(status.gpu_now("0"))
        with patch.object(status.shutil, "which", return_value="nvidia-smi.exe"), \
             patch.object(subprocess, "run") as query:
            query.return_value.stdout = "19443,24463,91,56,N/A\r\n"
            self.assertEqual(status.gpu_now("1"), dict(used_mib=19443, total_mib=24463,
                                                       utilization_pct=91, temperature_c=56))
            self.assertEqual(query.call_args.args[0][:3], ["nvidia-smi.exe", "-i", "1"])
            query.side_effect = subprocess.TimeoutExpired("gpu", 3)
            self.assertIsNone(status.gpu_now("1"))
        self.start()
        with patch.object(status, "gpu_now", side_effect=AssertionError):
            self.command()
            self.m["protocol"]["gpu_sampling"] = "auto"
            self.m["protocol_id"] = fingerprint(self.m["protocol"])
            write_json(self.folder / "manifest.json", self.m)
            self.command("--no-gpu")
        with patch.object(status, "gpu_now", return_value=dict(temperature_c=56)):
            self.assertIn("56 C", self.command())

    def test_watch_verifies_completion_before_exiting(self):
        lookup = {t.prompt(): t for t in self.tasks}
        worker = mock_worker(self.tasks)
        def respond(m, messages):
            return mock_reply(answer(lookup[messages[0]["content"]]))
        with redirect_stdout(io.StringIO()), patch.object(transport, "sample", side_effect=respond), \
             patch.object(evaluate, "docker", side_effect=lambda job, image: worker(job)):
            runner.execute(self.m, self.folder, self.tasks)
        completion = self.folder / "complete.json"
        saved = completion.read_bytes()
        completion.unlink()
        with patch.object(status.time, "sleep", side_effect=lambda _: completion.write_bytes(saved)):
            output = self.command("--watch", "--json")
        self.assertEqual([json.loads(s)["state"] for s in output.splitlines()], ["finalizing", "complete"])
        self.assertIn("Verified results", self.command())
        (self.folder / "report.md").write_text("edited")
        self.assertIn("evidence changed", self.command(exit_code=2))
