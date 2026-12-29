"""Offline contracts for preview.4 and the four-domain Challenge pack."""
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from bench.tasks import fingerprint
from controller import __main__ as cli
from controller import dashboard, diagnostics, expanded, protocol, report, runner, scope
from controller.challenge import controls
from engineering import evaluate, transport
from controller.tests.test_lab import answer, mock_worker
from controller.tests.test_core import IMAGE
from controller.tests.test_challenge import record
from tools import operations
from controller.core.protocol import descriptor


class Collection(unittest.TestCase):
    def test_domain_and_control_contract(self):
        items = expanded.suite()
        self.assertEqual(len({t.id for t in items}), 16)
        self.assertEqual(len(expanded.suite(True)), 4)
        for slug in scope.CORE:
            self.assertEqual(sum(t.domain == scope.DOMAINS[slug].title for t in items), 4)
        for t in items:
            self.assertEqual(len(t.cases), 28)
            self.assertEqual(t.parse(answer(t)), t.correct)
            self.assertEqual(len(t.controls), 4)
            self.assertEqual(t.dev, 4)
            if t.id.startswith("CP"):
                self.assertEqual(t.editable, ["engine.cpp", "policy.cpp"])
                self.assertIn("CMakeLists.txt", t.base)
                self.assertIsNone(t.parse(t.correct["engine.cpp"]))

    def test_anchor_vectors(self):
        tasks = {t.id: t for t in expanded.suite()}
        for name, result in {
            "PY-041": [0, 3, 0, 6, 2], "PY-042": [0, 1, 3, 1, 1, 3],
            "PY-043": [-9, -1, 1], "PY-044": [0, 1, 0],
            "CP-041": [1, 2, 2, 0, 4, 0, 2, 300, 301, 5, 0, 1, 302],
            "CP-042": [4, 0, 1, 15, 8, 1, 11], "CP-043": [10, 10, 12, 13, -1, -1, -1],
            "CP-044": [1, 0, 1, 0, 1, 0, 0, 1, 1, 0, 1, 0, 0,
                       1, 11, 0, 1, 10, 0, 0, 11, 0, 1, 10, 0, 0, 11, 11, 1, 10, 0],
            "CV-041": [1]*12, "CV-042": [0], "CV-043": [-1]*7+[0]+[-1]*7,
            "CV-044": [0]*6,
        }.items():
            self.assertEqual(tasks[name].expected[0], result, name)
        # A clean journal is never flushable, even at depth zero.
        self.assertEqual(tasks["CP-044"].cases[8][0][0:2], [0, 0])
        self.assertEqual(tasks["CP-044"].expected[8][0], 0)
        self.assertEqual(tasks["CV-042"].expected[1], [1, 0])
        self.assertEqual(tasks["CV-043"].expected[1][7:9], [28, 35])

    def test_periodic_routes_can_cross_long_idle_intervals(self):
        from domains.cpp.routing import build
        self.assertEqual(build().expected[26], [63, 0, 127, 254, 381, 508])

    def test_receipt_plan_and_dashboard(self):
        home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.object(operations, "linux_engine"))
        self.enterContext(patch.object(evaluate, "image_id", return_value=IMAGE))
        self.enterContext(patch.object(protocol, "RUNS", home / "runs"))
        self.enterContext(patch.object(controls, "RECEIPTS", home / "checks"))
        self.enterContext(redirect_stdout(io.StringIO()))
        profile = "challenge-2"
        code = controls.code_id(profile)
        path = controls.path_for(code, IMAGE, profile)
        self.assertNotEqual(path, controls.path_for(code, IMAGE))
        items = expanded.suite()
        data = dict(pack=profile, code=code, image=IMAGE, tasks=[descriptor(t) for t in items],
                    controls={t.id: record(t) for t in items})
        path.parent.mkdir(parents=True)
        path.write_text(json.dumps(dict(data, digest=fingerprint(data))))
        with self.assertRaises(ValueError):
            controls.verify(IMAGE)
        args = cli.parse(["run", "trial", "--profile", profile, "--context", "131072",
                          "--model", "fixture", "--base-url", "http://127.0.0.1:8080/v1",
                          "--gpu", "off", "--transport", "direct", "--smoke"])
        m, folder, archive = protocol.plan(args)
        self.assertEqual(folder.parent, home / "runs" / profile)
        self.assertFalse(archive.exists())
        self.assertEqual(m["protocol"]["pack"], profile)
        projects = protocol.validate(m)
        worker = mock_worker(projects)
        replies = {t.prompt(): answer(t) for t in projects}

        def respond(url, windows, path, timeout, body):
            self.assertEqual(body["temperature"], 0.2)
            self.assertGreater(body["seed"], 0)
            self.assertEqual(path, "chat/completions")
            return dict(choices=[dict(message=dict(content=replies[body["messages"][0]["content"]]),
                                      finish_reason="stop")],
                        generation_settings={"seed": 82, "temperature": 0.25, "secret": "private-data"})

        with patch.object(transport, "request", side_effect=respond) as request, \
                patch.object(evaluate, "docker", side_effect=lambda packet, image: worker(packet)):
            stats = runner.execute(m, folder)
            self.assertIs(transport.request, request)
            self.assertEqual(request.call_count, 4)
        self.assertEqual(stats["direct"]["score"], 100)
        view = dashboard.verified_data([folder])
        self.assertEqual(view, json.loads((folder/"dashboard.json").read_text()))
        self.assertNotIn("private-data", json.dumps(view))
        self.assertNotIn("calibration", view)
        run = view["runs"][0]
        self.assertIsNone(run["efficiency"]["completion_tokens_per_request_second"])
        self.assertEqual(run["sampling"]["provider"]["seed"], dict(coverage=4, constant=82, distinct=1))
        self.assertEqual(run["sampling"]["provider"]["temperature"]["constant"], 0.25)
        self.assertEqual(run["sampling"]["requested"]["seed"], "distinct")
        self.assertEqual(run["sampling"]["seed_check"]["mismatched"], 4)
        self.assertEqual(run["repetition"]["direct"]["comparable"], 0)
        args.smoke, args.confirmation, args.domain = False, True, "cpp"
        confirmed, _, _ = protocol.plan(args)
        self.assertEqual(len(confirmed["protocol"]["schedule"]), 20)
        self.assertEqual(len(protocol.validate(confirmed)), 4)
        with self.assertRaises(ValueError):
            protocol.compatible(confirmed, report.load(folder)[0])

    def test_prior_challenge_read_only(self):
        tasks = scope.projects("cpp", profile="challenge")
        p = protocol.settings(tasks, "cpp", False, "challenge")
        p.pop("generation_seeds")
        p.update(version=protocol.PRIOR_CHALLENGE, code=protocol.CHALLENGE_CODE,
                 pack_code=protocol.CHALLENGE_PACK_CODE, context=131072, image=IMAGE, windows=True,
                 gpu_sampling="auto", tasks=[controls.validate(t, record(t)) for t in tasks])
        m = dict(protocol=p, protocol_id=fingerprint(p))
        self.assertEqual(len(protocol.validate(m, reading=True)), 4)
        with self.assertRaises(ValueError):
            protocol.validate(m)
        p["pack_code"] = "0"*64
        with self.assertRaises(ValueError):
            protocol.validate(dict(m, protocol_id=fingerprint(p)), reading=True)


class Evidence(unittest.TestCase):
    def test_repeated_replies_and_unchanged_repairs_are_independent(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        (root / "answers").mkdir()
        m = dict(protocol=dict(case_seed=1, temperature=.2, max_tokens=8192,
                               tasks=[dict(id="P", editable=["main.py"])]))
        src = "def f(): return 1"
        rows, trials = [], []
        for i, (direct, repair) in enumerate([(src, src), (src, src+"\n"), (src, "")], 1):
            calls = {}
            for stage, text in (("direct", direct), ("repair", repair)):
                calls[stage] = dict(failure=None if text else "generation_timeout")
                reply = dict(calls[stage], content=text)
                (root/"answers"/f"P-{i}-{stage}.json").write_text(json.dumps(dict(reply=reply)))
            rows.append(dict(id="P", trial=i, requests=calls, selected="direct",
                             development=dict(repair=dict(status="wrong_answer" if repair else "generation_timeout"))))
            trials.append(dict(id="P", attempted=True, selected="direct"))
        def summary():
            return dict(solved=0, attempts=3, status_counts=dict(wrong_answer=1, truncated=1, build_error=1))
        run = dict(trials=trials, repairs={}, direct=summary(), assisted=summary(),
                   request_s=3, active_s=5, completion_tokens=120)
        diagnostics.enrich(run, m, rows, root)
        self.assertEqual(run["repetition"]["direct"], dict(identical=1, comparable=1))
        self.assertEqual(run["repetition"]["repair"]["comparable"], 0)
        self.assertEqual(run["repairs"]["same_reply_attempted"]["rate"], .5)
        self.assertEqual(run["repairs"]["same_source_attempted"]["rate"], 1)
        self.assertEqual(run["repairs"]["same_reply_attempted"]["unknown"], 1)
        self.assertEqual(run["repairs"]["budget_misses"], 1)
        self.assertIsNone(run["repairs"]["same_reply_accepted"]["rate"])
        self.assertIsNone(run["efficiency"]["active_seconds_per_assisted_solve"])
        self.assertEqual(run["efficiency"]["completion_tokens_per_request_second"], 40)
        for key in ("budget_misses", "wrong_answers", "other_failures"):
            self.assertEqual(run["direct"][key], 1)

    def test_transport_cleanup_and_partial_evidence(self):
        self.assertFalse(diagnostics.reported({"sampling": {"seed": True, "temperature": float("nan")}}))
        self.assertIsNone(diagnostics.repeat_stats([None, None])["all_identical"])
        self.assertEqual(diagnostics.repeat_stats(["a", "a", "b"])["duplicates"], 1)
        before = transport.request, transport.sample
        with self.assertRaises(RuntimeError):
            with diagnostics.observe({}, "P", 1):
                raise RuntimeError()
        self.assertEqual(before, (transport.request, transport.sample))
