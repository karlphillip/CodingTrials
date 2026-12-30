"""Public entry points, including a complete round trip with in-memory responders."""

import hashlib
import io
import json
import os
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

import codingtrials as app
from bench.tasks import fingerprint
from controller.tests.test_lab import P, answer, mock_reply, mock_worker
from tools import manifest as checksums, operations as ops

IMAGE = "sha256:" + "1" * 64
URL = "http://127.0.0.1:8080/v1"


class Launcher(unittest.TestCase):
    def setUp(self):
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.receipt = self.home / "checks" / "v2.1" / "worker.json"
        self.enterContext(patch.object(ops, "CHECKS", self.receipt))
        self.enterContext(patch.object(ops, "RUNS", self.home / "runs"))
        self.enterContext(patch.dict(os.environ, {}, clear=True))
        self.output = self.enterContext(redirect_stdout(io.StringIO()))

    def args(self, *extra):
        return app.parser().parse_args(["run", "fixture", "--model", "fixture",
                                        "--base-url", URL, "--context", "8192",
                                        "--transport", "direct", *extra])

    def fake_engine(self):
        self.enterContext(patch.object(ops, "linux_engine"))
        self.enterContext(patch.object(ops.evaluate, "image_id", return_value=IMAGE))
        info = [dict(ops.evaluate.task_info(t), baseline_failed=[1, 2, 5]) for t in P.values()]
        return self.enterContext(patch.object(ops.evaluate, "verified", return_value=info))

    def test_release_and_manifest(self):
        ops.verify_sources()
        self.assertEqual((ops.ROOT / "SHA256SUMS").read_text(), checksums.generate())

    def test_platform_routing(self):
        with patch.object(ops.platform, "release", return_value="linux"):
            self.assertEqual(ops.route("auto"), "direct")
            os.environ["WSL_DISTRO_NAME"] = "Example"
            self.assertEqual(ops.route("auto"), "windows")
            self.assertEqual(ops.route("direct"), "direct")

    def test_empty_settings_match_unset_without_selecting_a_server(self):
        baseline = app.parser().parse_args(["run", "fixture", "--plan"])
        os.environ.update(dict.fromkeys(app.FORWARDED, ""))
        args = app.parser().parse_args(["run", "fixture", "--plan"])
        self.assertEqual(vars(args), vars(baseline))
        self.assertEqual((args.context, args.transport), (0, "auto"))
        self.assertIsNone(args.base_url)
        with patch.object(ops, "discover") as discover, self.assertRaisesRegex(ValueError, "base-url"):
            ops.evaluate_model(args)
        discover.assert_not_called()

    def test_doctor_routes_empty_setting_and_rejects_mistakes(self):
        os.environ.update(WSL_DISTRO_NAME="Fixture", LEB_TRANSPORT="")
        with patch.object(ops, "linux_engine", side_effect=ValueError("No engine")):
            ops.doctor(False)
        self.assertEqual(json.loads(self.output.getvalue())["transport"], "windows")
        os.environ["LEB_TRANSPORT"] = "windwos"
        with self.assertRaisesRegex(ValueError, "Unknown transport"):
            ops.doctor(False)

    def test_nonempty_settings_and_command_line_precedence(self):
        os.environ.update(LEB_BASE_URL=URL, LEB_MODEL="chosen", LEB_CONTEXT="8192",
                          LEB_TRANSPORT="windows", LEB_RUNTIME="local runtime")
        args = app.parser().parse_args(["run", "fixture", "--context", "16384", "--transport", "direct"])
        self.assertEqual((args.base_url, args.model, args.runtime), (URL, "chosen", "local runtime"))
        self.assertEqual((args.context, args.transport), (16384, "direct"))

    def test_windows_handoff_skips_empty_overrides(self):
        os.environ.update(dict.fromkeys(app.FORWARDED, ""))
        os.environ.update(LEB_CONTEXT="0", LEB_BASE_URL=URL, WSLENV="LOCAL/u")
        with patch.object(app.shutil, "which", return_value="wsl.exe"), \
                patch.object(app.subprocess, "call", return_value=0) as send:
            self.assertEqual(app.handoff(["doctor"]), 0)
        self.assertEqual(send.call_args.kwargs["env"]["WSLENV"], "LOCAL/u:LEB_BASE_URL/u:LEB_CONTEXT/u")

    def test_test_process_ignores_live_model_settings(self):
        os.environ.update(LEB_BASE_URL="", LEB_CONTEXT="bad", LEB_API_KEY="fixture-value",
                          LEB_MODEL="chosen", WSL_DISTRO_NAME="Fixture")
        with patch.object(ops.subprocess, "run") as child:
            ops.test()
        self.assertEqual(child.call_args.kwargs["env"], {"WSL_DISTRO_NAME": "Fixture"})
        self.assertEqual(os.environ["LEB_MODEL"], "chosen")

    def test_windows_handoff(self):
        os.environ.update(LEB_API_KEY="fixture-value", WSLENV="LOCAL/u:LEB_API_KEY/u",
                          CODINGTRIALS_DISTRO="Chosen")
        args = ["report", r"C:\Test folder\run"]
        with patch.object(app.shutil, "which", return_value="wsl.exe"), \
                patch.object(app.subprocess, "call", return_value=7) as send:
            self.assertEqual(app.handoff(args), 7)
        argv = send.call_args.args[0]
        self.assertEqual(argv[:3], ["wsl.exe", "--distribution", "Chosen"])
        self.assertEqual(argv[-2:], args)
        self.assertNotIn("fixture-value", " ".join(argv))
        self.assertEqual(send.call_args.kwargs["env"]["WSLENV"], "LOCAL/u:LEB_API_KEY/u")

    def test_controller_paths(self):
        os.environ["WSL_DISTRO_NAME"] = "Example"
        with patch.object(app.subprocess, "check_output", return_value="/mnt/c/Two words/data\n") as call:
            self.assertEqual(app.input_path(r"C:\Two words\data"), Path("/mnt/c/Two words/data"))
            self.assertEqual(app.input_path(r"runs\other"), Path("runs/other"))
            self.assertEqual(app.input_path("/home/example/data"), Path("/home/example/data"))
        call.assert_called_once()

    def test_missing_engine_has_diagnostic(self):
        with patch.object(ops, "linux_engine", side_effect=ValueError("No engine")):
            self.assertEqual(ops.doctor(True), 1)
        result = json.loads(self.output.getvalue())
        self.assertFalse(result["ready"])
        self.assertIn("No engine", result["issues"])

    def test_endpoint_must_be_local(self):
        for url in ["http://0.0.0.0:9000/v1", "http://server:8080/v1", URL + "?query", "http://127.0.0.1:0/v1"]:
            with self.subTest(url=url), self.assertRaises(ValueError):
                ops.local_endpoint(self.args("--base-url", url))

    def test_plan_cannot_start_inference(self):
        self.fake_engine()
        with patch.object(ops, "discover") as discover, patch.object(ops.run, "execute") as execute:
            ops.evaluate_model(self.args("--plan"))
        discover.assert_not_called()
        execute.assert_not_called()
        self.assertEqual(json.loads(self.output.getvalue())["tasks"], 16)
        self.assertFalse(ops.RUNS.exists())

    def test_protocol_mismatch_precedes_discovery(self):
        self.fake_engine()
        baseline = ops.plan(self.args())[0]
        with patch.object(ops.reporting, "load", return_value=(baseline, [], {})), \
                patch.object(ops, "discover") as discover, self.assertRaisesRegex(ValueError, "context"):
            ops.evaluate_model(self.args("--match", "previous", "--context", "4096"))
        discover.assert_not_called()

    def test_wrong_model_does_not_create_run(self):
        self.fake_engine()
        with patch.object(ops, "discover", return_value={"data": [{"id": "other"}]}), \
                self.assertRaisesRegex(ValueError, "advertised"):
            ops.evaluate_model(self.args())
        self.assertFalse(ops.RUNS.exists())

    def test_resume_protects_completed_runs_and_settings(self):
        self.fake_engine()
        manifest, _, out, _ = ops.plan(self.args())
        out.mkdir(parents=True)
        (out / "manifest.json").write_text(json.dumps(manifest))
        self.assertEqual(ops.plan(self.args("--resume"))[0], manifest)
        with self.assertRaisesRegex(ValueError, "configuration"):
            ops.plan(self.args("--resume", "--model", "other"))
        (out / "complete.json").write_text("{}")
        with self.assertRaisesRegex(ValueError, "incomplete"):
            ops.plan(self.args("--resume"))

    def test_refuse_v20_receipt_without_overwriting_it(self):
        old = self.home / "checks" / "worker.json"
        old.parent.mkdir()
        record = dict(version="2.0.0", code=ops.WORKER_RELEASE, seed=ops.cli.SEED, image=IMAGE, controls={})
        original = json.dumps(dict(record, digest=fingerprint(record)))
        old.write_text(original)
        digest = hashlib.sha256((ops.ROOT / "labworker/launch.py").read_bytes()).hexdigest()
        with patch.object(ops, "test"), patch.object(ops, "linux_engine"), \
                patch.object(ops.evaluate, "image_id", return_value=IMAGE), \
                patch.object(ops, "docker_output", side_effect=[IMAGE, digest]):
            with self.assertRaisesRegex(ValueError, "Control report mismatch"):
                ops.setup(old)
        self.assertEqual(old.read_text(), original)
        self.assertFalse(self.receipt.exists())

    def test_import_never_rebuilds_or_replaces_receipt(self):
        verified = self.fake_engine()
        old = self.home / "old.json"
        old.write_bytes(b"fixture")
        digest = hashlib.sha256((ops.ROOT / "labworker/launch.py").read_bytes()).hexdigest()
        with patch.object(ops, "test"), patch.object(ops.subprocess, "run") as build, \
                patch.object(ops, "docker_output", side_effect=["", IMAGE, digest, IMAGE, digest]):
            with self.assertRaisesRegex(ValueError, "original worker"):
                ops.setup(old)
            ops.setup(old)
            self.assertEqual(self.receipt.read_bytes(), old.read_bytes())
            self.assertEqual(verified.call_count, 2)
            old.write_bytes(b"different")
            with self.assertRaisesRegex(ValueError, "differs"):
                ops.setup(old)
            self.assertEqual(self.receipt.read_bytes(), b"fixture")
            build.assert_not_called()

    def test_invalid_receipt_never_copied(self):
        self.fake_engine().side_effect = ValueError("Invalid receipt")
        old = self.home / "bad.json"
        old.write_bytes(b"bad")
        digest = hashlib.sha256((ops.ROOT / "labworker/launch.py").read_bytes()).hexdigest()
        with patch.object(ops, "test"), patch.object(ops, "docker_output", side_effect=[IMAGE, digest]), \
                self.assertRaisesRegex(ValueError, "Invalid receipt"):
            ops.setup(old)
        self.assertFalse(self.receipt.exists())

    def test_fixture_to_verified_archive(self):
        self.fake_engine()
        worker = mock_worker(P.values())
        replies = {t.prompt(): mock_reply(answer(t)) for t in P.values()}
        with patch.object(ops, "discover", return_value={"data": [{"id": "fixture"}]}), \
                patch.object(ops.transport, "sample", side_effect=lambda m, msgs: replies[msgs[0]["content"]]), \
                patch.object(ops.evaluate, "docker", side_effect=lambda j, img: worker(j)):
            ops.dispatch(self.args())
        folder = ops.RUNS / "fixture-projects"
        manifest, rows, _ = ops.reporting.load(folder)
        self.assertEqual(manifest["model"], "fixture")
        self.assertEqual(len(rows), len(P))
        self.assertTrue(folder.with_suffix(".zip").is_file())
