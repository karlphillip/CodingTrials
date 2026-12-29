"""Network-free request, evidence and resume tests for generation seeds."""
import json
from unittest import TestCase
from unittest.mock import patch

from bench.tasks import fingerprint
from controller import diagnostics, protocol, report, runner, scope, seeds
from controller.tests import test_diagnostics as fixtures
from controller.tests.test_lab import answer, mock_worker
from engineering import evaluate, transport


class GenerationSeeds(TestCase):
    def test_schedule_is_stable_across_scopes_and_distinct(self):
        projects = scope.projects("all", profile="complete")
        order = protocol.schedule(projects, False, "complete", repeats=5)
        self.assertEqual(len(order), 440)
        self.assertEqual(seeds.value("CP-042", 1, "direct"), 1166668677)
        schedule = {(key, n, stage): seeds.value(key, n, stage)
                    for key, n in order for stage in ("direct", "repair")}
        self.assertEqual(len(set(schedule.values())), 880)
        self.assertTrue(all(0 < v < 2**31 for v in schedule.values()))
        with patch.object(seeds, "value", return_value=42), self.assertRaisesRegex(ValueError, "collision"):
            seeds.policy(order, "distinct")

    def setUp(self):
        self.fixture = fixtures.Budget()
        self.addCleanup(self.fixture.doCleanups)
        self.fixture.setUp()

    def test_plan_and_binding(self):
        def plan(*args):
            return protocol.plan(self.fixture.args(8192, *args))[0]

        m = plan()
        self.assertEqual(m["protocol_id"], plan("--model", "different")["protocol_id"])
        self.assertEqual(m["protocol"]["generation_seeds"]["mode"], "distinct")
        self.assertNotEqual(m["protocol_id"], plan("--seed-policy", "omitted")["protocol_id"])
        p = m["protocol"]
        p["generation_seeds"]["schedule_digest"] = "0"*64
        with self.assertRaises(ValueError):
            protocol.validate(dict(m, protocol_id=fingerprint(p)))
        del p["generation_seeds"]
        with self.assertRaises(ValueError):
            protocol.validate(dict(m, protocol_id=fingerprint(p)))

    def test_omitted_and_partial_telemetry(self):
        folder = self.fixture.fixture(8192, "--seed-policy", "omitted")
        _, rows, _ = report.load(folder)
        self.assertFalse(any("requested_seed" in c for r in rows for c in r["requests"].values()))
        data = json.loads((folder/"dashboard.json").read_text())["runs"][0]
        self.assertEqual(data["sampling"]["seed_check"]["omitted"], 6)
        self.assertTrue(any("identical direct" in w for w in data["sampling"]["warnings"]))

    def test_cached_direct_does_not_shift_repair_seed(self):
        m, folder, _ = protocol.plan(self.fixture.args(8192))
        t, = protocol.validate(m)
        worker = mock_worker([t])
        calls = []

        def send(url, windows, path, timeout, body):
            calls.append(body["seed"])
            result = dict(choices=[dict(message=dict(content=answer(t)),
                                        finish_reason="length" if len(body["messages"]) == 1 else "stop")])
            if len(calls) <= 4:
                result["seed"] = body["seed"] if len(calls) <= 3 else 0
            return result

        with patch.object(transport, "request", side_effect=send), \
             patch.object(evaluate, "docker", side_effect=lambda packet, image: worker(packet)):
            with patch.object(evaluate, "batch", side_effect=RuntimeError("pause")), self.assertRaises(RuntimeError):
                runner.execute(m, folder)
            self.assertEqual(calls, [seeds.value(t.id, 1, "direct")])
            runner.execute(m, folder, resume=True)
        self.assertEqual(calls, [seeds.value(t.id, n, stage)
                                 for n in range(1, 4) for stage in ("direct", "repair")])
        data = json.loads((folder/"dashboard.json").read_text())["runs"][0]
        self.assertEqual(data["sampling"]["seed_check"],
                         dict(matched=3, mismatched=1, unreported=2, omitted=0))
        self.assertEqual(data["trials"][0]["requested_seeds"]["repair"], calls[1])
        self.assertEqual(report.load(folder)[2]["requests"], 6)
        with self.assertRaises(ValueError):
            seeds.verify(m["protocol"], t.id, 1, "repair", {"requested_seed": calls[0]})

    def test_backend_rejection_does_not_retry_or_downgrade(self):
        m = protocol.plan(self.fixture.args(8192))[0]
        with patch.object(transport, "request", side_effect=ValueError("rejected")) as send, \
             diagnostics.observe(m, "CG-032", 1), self.assertRaisesRegex(ValueError, "rejected"):
            transport.sample(m, [{"role": "user", "content": "fixture"}])
        send.assert_called_once()
        self.assertEqual(send.call_args.args[-1]["seed"], seeds.value("CG-032", 1, "direct"))

    def test_preview6_remains_read_only(self):
        m, _, _ = protocol.plan(self.fixture.args(8192))
        old = m["protocol"]
        old.pop("generation_seeds")
        old.update(version=protocol.PREVIEW6, code=protocol.PREVIEW6_CODE)
        m["protocol_id"] = fingerprint(old)
        self.assertEqual(len(protocol.validate(m, reading=True)), 1)
        with self.assertRaises(ValueError):
            protocol.validate(m)
        old["generation_seeds"] = {"mode": "omitted"}
        m["protocol_id"] = fingerprint(old)
        with self.assertRaises(ValueError):
            protocol.validate(m, reading=True)
