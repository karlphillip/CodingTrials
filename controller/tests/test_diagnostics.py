"""Local protocol, monitoring and privacy fixtures. No live endpoint or GPU."""

from contextlib import redirect_stdout, redirect_stderr
import fcntl
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from bench.grader import InfrastructureError
from bench.tasks import fingerprint
from controller import __main__ as cli
from controller import dashboard, diagnostics, monitor, protocol, report, runner, runtime, study, telemetry
from controller.challenge import controls
from engineering import evaluate, transport
from controller.tests.test_lab import answer, mock_worker
from controller.tests.test_core import IMAGE
from controller.tests.test_challenge import record
from tools import operations


class Budget(unittest.TestCase):
    def setUp(self):
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.object(protocol, "RUNS", self.home))
        self.enterContext(patch.object(operations, "linux_engine"))
        self.enterContext(patch.object(evaluate, "image_id", return_value=IMAGE))
        self.enterContext(patch.object(controls, "verify", side_effect=lambda image, profile:
            [controls.validate(t, record(t)) for t in protocol.scope.CHALLENGES[profile].suite()]))
        self.discover = self.enterContext(patch.object(operations, "discover",
                                                       side_effect=AssertionError("network")))
        self.enterContext(redirect_stdout(io.StringIO()))
        self.base = ["run", "fixture", "--profile", "challenge-2", "--domain", "graphics",
                     "--model", "fixture", "--base-url", "http://127.0.0.1:8080/v1",
                     "--gpu", "off", "--transport", "direct", "--context", "131072"]

    def args(self, cap, *fields):
        return cli.parse(self.base+["--budget", str(cap), "--project", "CG-032", *fields])

    def test_plans_and_rejections(self):
        normal = protocol.plan(cli.parse(self.base))[0]["protocol"]
        self.assertEqual(normal["max_tokens"], 8192)
        self.assertEqual(normal["timeout_s"], 300)
        self.assertEqual(len(normal["schedule"]), 12)
        for cap in protocol.BUDGETS:
            args = self.args(cap, "--plan")
            with redirect_stdout(io.StringIO()) as out:
                runner.benchmark(args)
            data = json.loads(out.getvalue())
            self.assertEqual(data["requests_sent"], 0)
            self.assertFalse(data["ranked"])
            self.assertEqual(data["direct_budget"], 3)
            self.assertEqual(data["max_tokens"], cap)
            self.assertEqual(data["timeout_s"], 900)
            self.assertFalse(Path(data["output"]).exists())
            self.assertEqual(protocol.plan(args)[0]["protocol"]["max_tokens"], cap)
        self.discover.assert_not_called()
        for flags in (["--match", "A"], ["--smoke"], ["--confirmation"], ["--budget","12000"]):
            with redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
                self.args(8192, *flags)
        with self.assertRaises(ValueError):
            protocol.plan(self.args(32768, "--context", "32768"))
        with self.assertRaises(ValueError):
            protocol.plan(self.args(16384, "--project", "CP-041"))

    def fixture(self, cap, *options):
        m, folder, archive = protocol.plan(self.args(cap, *options))
        task, = protocol.validate(m)
        worker = mock_worker([task])

        def reply(url, windows, path, timeout, body):
            self.assertEqual(body["max_tokens"], cap)
            self.assertEqual(timeout, 900)
            return dict(choices=[dict(message=dict(content=answer(task)),
                                      finish_reason="length" if len(body["messages"]) == 1 else "stop")],
                        timings={"drafts_offered": 7, "drafts_accepted": 3, "other": "secret"})
        with patch.object(transport, "request", side_effect=reply) as calls, \
             patch.object(evaluate, "docker", side_effect=lambda packet, image: worker(packet)):
            runner.execute(m, folder)
            self.assertEqual(calls.call_count, 6)
        self.assertEqual(report.load(folder)[2]["assisted"]["solved"], 3)
        return folder

    def test_challenge3_smoke_with_device_samples(self):
        args = cli.parse(self.base[:3] + ["challenge-3"] + self.base[6:] + ["--smoke", "--gpu", "auto", "--telemetry"])
        m, folder, _ = protocol.plan(args)
        projects = {t.id: t for t in protocol.validate(m)}
        self.assertEqual(len(projects), 4)
        worker = mock_worker(projects.values())
        replies = iter(answer(projects[key]) for key, _ in m["protocol"]["schedule"])

        def reply(*args, **kwargs):
            return dict(choices=[dict(message=dict(content=next(replies)), finish_reason="stop")])

        def sample(device):
            device.tool = "fixture"
            with patch.object(telemetry, "available_ram", return_value=7600), \
                 patch.object(telemetry.subprocess, "run") as query:
                query.return_value.stdout = "100, 200, 55.0, [N/A]"
                device.sample()
        with patch.object(telemetry.Device, "begin", sample), \
             patch.object(transport, "request", side_effect=reply) as calls, \
             patch.object(evaluate, "docker", side_effect=lambda packet, image: worker(packet)):
            runner.execute(m, folder)
            self.assertEqual(calls.call_count, 4)
        data = dashboard.verified_data([folder])["runs"][0]
        self.assertEqual(data["peak_mib"], 100)
        self.assertEqual(data["device"]["min_available_ram_mib"], 7600)
        self.assertEqual(data["device"]["peak_gpu_c"], 55)
        self.assertIsNone(data["device"]["estimated_gpu_wh"])
        self.assertEqual(data["device"]["power_samples"], 0)

    def test_within_model_study_and_repair_accounting(self):
        folders = [self.fixture(k) for k in reversed(protocol.BUDGETS)]
        out = self.home/"caps.json"
        study.export(folders, out)
        results = json.loads(out.read_text())
        self.assertEqual([r["max_tokens"] for r in results["runs"]], list(protocol.BUDGETS))
        self.assertFalse(results["ranked"])
        for r in results["runs"]:
            self.assertEqual((r["truncations"], r["fixes"], r["requests"]), (3,3,6))
        with self.assertRaises(FileExistsError):
            study.export(folders, out)
        with self.assertRaises(ValueError):
            study.summarize(folders[:1]*2)
        with self.assertRaises(ValueError):
            report.compare(*folders[:2])
        with self.assertRaises(ValueError):
            dashboard.verified_data(folders)
        data = dashboard.verified_data(folders[:1])
        self.assertNotIn("secret", json.dumps(data))
        self.assertEqual(data["runs"][0]["drafting"]["accepted"], 18)
        self.assertEqual(data["runs"][0]["truncations"], 3)
        self.assertEqual(monitor.snapshot(folders[0])["state"], "verified")
        self.base[1] = "changed"
        other = self.fixture(8192, "--runtime", "other engine")
        with self.assertRaisesRegex(ValueError, "Only the token budget"):
            study.summarize([folders[0], other])
        (other/"report.md").write_text("corrupt")
        with self.assertRaises(ValueError):
            monitor.snapshot(other)

    def test_stale_session_and_resume_identity(self):
        m, folder, _ = protocol.plan(self.args(8192))
        folder.mkdir(parents=True)
        runner.prepare(folder, m, False)
        session = folder/"sessions"/"001.json"
        session.write_text(json.dumps({"state": "active", "at_utc": "fixture"}))
        with (folder/".writer").open("a") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            self.assertEqual(monitor.snapshot(folder)["state"], "running")
        self.assertEqual(monitor.snapshot(folder)["state"], "incomplete")
        with self.assertRaises(ValueError):
            protocol.plan(self.args(16384, "--resume"))
        with self.assertRaises(ValueError):
            protocol.plan(self.args(8192, "--resume", "--hardware", "changed"))
        self.assertEqual(protocol.plan(self.args(8192, "--resume"))[0], m)
        session.write_text(json.dumps({"state": "interrupted"}))
        self.assertEqual(monitor.snapshot(folder)["state"], "interrupted")

    def test_forged_scopes(self):
        m = protocol.plan(self.args(8192))[0]
        for field, value in (("project", "CG-016"), ("study","fake"), ("max_tokens",4096),
                             ("timeout_s",300), ("telemetry",False)):
            p = dict(m["protocol"], **{field:value})
            with self.assertRaises(ValueError):
                protocol.validate(dict(m, protocol=p, protocol_id=fingerprint(p)))

    def test_archive_version_is_read_only(self):
        m = protocol.plan(cli.parse(self.base))[0]
        m["protocol"].pop("generation_seeds")
        p = dict(m["protocol"], version=protocol.PREVIEW4, code=protocol.PREVIEW4_CODE,
                 pack_code=protocol.PREVIEW4_PACKS["challenge-2"])
        old = dict(m, protocol=p, protocol_id=fingerprint(p))
        self.assertEqual(len(protocol.validate(old, reading=True)), 4)
        with self.assertRaises(ValueError):
            protocol.validate(old)
        wrong = dict(p, max_tokens=16384)
        with self.assertRaises(ValueError):
            protocol.validate(dict(old, protocol=wrong, protocol_id=fingerprint(wrong)), reading=True)


class Runtime(unittest.TestCase):
    def test_startup_is_scoped_and_allowlisted(self):
        path = Path(self.enterContext(tempfile.TemporaryDirectory()))/"engine.log"
        text = """[ncx] READY: old
[ncx] DMTP-5 loaded: 64/512 experts (12 MiB, top_k=6, rmode=0)
[ncx] serve: speculative decode off
[ncx] READY: new
[ncx] DMTP-5 loaded: 512/512 experts (939.0 MiB, top_k=10, rmode=0)
[ncx] serve: speculative decode on (experts in VRAM 47%)
[strata] sampling defaults from the config: top_k=64
private request text
"""
        path.write_text(text)
        fields = runtime.startup(path)
        self.assertTrue(fields["speculative_decode"])
        self.assertEqual(fields["dmtp5"]["expert_top_k"], 10)
        self.assertEqual(fields["dmtp5"]["loaded"], 512)
        self.assertNotIn("private", runtime.annotate("fixture", path))
        path.write_text(text+"[ncx] GGUF opened: new\n")
        self.assertIsNone(runtime.startup(path))

    def test_model_listing_and_authentication(self):
        args = cli.parse(["inspect", "--model", "fixture", "--context","131072"])
        item = dict(id="fixture", status={"value":"loaded"}, n_ctx=131072, secret="private")
        with patch.object(operations, "discover", return_value={"data":[item]}):
            info = runtime.inspect(args)
            self.assertNotIn("private", json.dumps(info))
            self.assertEqual(info["generation_requests"], 0)
            item["context_length"] = "1024"
            with self.assertRaisesRegex(ValueError, "--context 131072 .*context_length=1024, n_ctx=131072") as ctx:
                runtime.inspect(args)
            self.assertNotIn("private", str(ctx.exception))
            self.assertEqual(args.context, 131072)
            for value in (True, "private"):
                item["context_length"] = value
                with self.assertRaisesRegex(ValueError, "Invalid server context") as ctx:
                    runtime.inspect(args)
                self.assertNotIn("private", str(ctx.exception))
        with patch.object(operations, "discover", side_effect=InfrastructureError("HTTP 401 private")):
            with self.assertRaisesRegex(InfrastructureError, "Desktop API gateway") as ctx:
                runtime.inspect(args)
            self.assertNotIn("private", str(ctx.exception))

    def test_power_intervals_and_gaps(self):
        def session(times):
            return dict(gpu=dict(observations=[
                dict(at_s=t, gpu_w=w, gpu_c=None, available_ram_mib=7000) for t,w in times]))
        result = telemetry.summary({"1":session([(0,60),(5,120),(10,None),(15,45),(27,150)]),
                                    "2":session([(0,120),(5,60)])})
        self.assertEqual(result["observed_s"], 10)
        self.assertEqual(result["estimated_gpu_wh"], .25)
        self.assertIsNone(result["peak_gpu_c"])
        self.assertIsNone(telemetry.summary({"1":session([(0,0)])})["estimated_gpu_wh"])
        self.assertIsNone(telemetry.number("[N/A]"))
        self.assertEqual(diagnostics.draft_counts(dict(drafts_offered=0, drafts_accepted=0)),
                         dict(offered=0,accepted=0))
        self.assertEqual(diagnostics.draft_counts(dict(draft_n=0,draft_n_accepted=1)), {})
