"""Challenge 4 integration tests. No endpoint, Docker process or model code runs."""
from collections import Counter
from contextlib import redirect_stdout, redirect_stderr
from io import StringIO
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import zipfile

from bench.endpoint import Deadline
from bench.grader import InfrastructureError
from bench.score import write_json
from bench.tasks import fingerprint
from controller import __main__ as cli
from controller import advanced, audit, frontier, monitor, pilot, scope, telemetry
from controller.challenge import controls
from controller.core.results import read
from controller.rounds import attempt, protocol, report, runner
from tools import report as csv_report, scorecard as view
from controller.tests.test_challenge import record
from controller.tests.test_core import IMAGE
from controller.tests.test_lab import answer, mock_worker
from engineering import evaluate, transport
from tools import operations


class Scorecard(unittest.TestCase):
    def test_fractional_and_whole_percentages(self):
        self.assertEqual(view.percent(23, 24), "95.8%")
        self.assertEqual(view.percent(5, 6), "83.3%")
        self.assertEqual(view.percent(6, 6), "100%")
        self.assertEqual(view.percent(0, 6), "0%")

    def test_elapsed_time(self):
        self.assertEqual(view.duration(2227.146), "37m 07s")
        self.assertEqual(view.duration(3599.8), "1h 00m 00s")
        self.assertEqual(view.duration(90061), "25h 01m 01s")
        self.assertEqual(view.duration(0.7), "0.7 s")

    def test_scored_plan_matches_original_challenge_four(self):
        settings = protocol.settings("all", False, 131072, True, "sha256:" + "1"*64, "3.12.3")
        self.assertEqual(fingerprint(settings),
                         "b0084f3fed7e1d034a7ebd85cd300425022d94a365ab5bd33ff500de4145f1a7")


class Rounds(unittest.TestCase):
    def setUp(self):
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.object(protocol, "RUNS", self.home))
        self.enterContext(patch.object(operations, "linux_engine"))
        self.enterContext(patch.object(evaluate, "image_id", return_value=IMAGE))
        self.enterContext(patch.object(controls, "verify", side_effect=lambda image, profile:
            [controls.validate(t, record(t)) for t in scope.CHALLENGES[profile].suite()]))
        self.enterContext(patch.object(telemetry.Device, "begin"))
        self.enterContext(patch.object(operations, "discover", return_value=dict(data=[
            dict(id="fixture", status="ready", context_length=131072)])))
        self.enterContext(redirect_stdout(StringIO()))
        self.task = frontier.suite(True)[0]
        self.sent = []
        self.queue = []
        self.enterContext(patch.object(transport, "request", side_effect=self.send))
        self.worker = self.enterContext(patch.object(evaluate, "docker",
            side_effect=lambda job, image: self.fake(job)))
        self.fake = mock_worker([self.task])

    def send(self, url, windows, path, timeout, data):
        self.sent.append((timeout, data))
        item = self.queue.pop(0)
        if isinstance(item, Exception):
            raise item
        if callable(item):
            item = item()
        return dict(model="fixture", choices=[dict(message=dict(content=item), finish_reason="stop")],
                    usage=dict(prompt_tokens=42, completion_tokens=100))

    def args(self, *flags, label="test", subset=True, effort="high"):
        return cli.parse(["benchmark", label, "--model", "fixture", "--context", "131072",
                          "--base-url", "http://127.0.0.1:47831/v1", "--transport", "direct",
                          "--model-name", "<test>", "--model-version", "Q5", "--effort", effort,
                          "--loops", "off", "--pictures", "on", "--drafting", "DFlash",
                          "--strata-version", "1", "--engine-version", "2",
                          *(["--domain", "python", "--smoke"] if subset else []), *flags])

    @property
    def folder(self):
        return self.home/"test-python-smoke"

    def test_control_contract_and_preserved_anchors(self):
        self.assertEqual(frontier.suite()[:20], advanced.suite())
        for t in frontier.suite(True):
            self.assertEqual(len(t.cases), 28)
            self.assertEqual(len(t.controls), 4)
            self.assertEqual(t.parse(answer(t)), t.correct)
            self.assertNotIn(next(iter(t.correct.values())), t.prompt())

    def test_effort_guard(self):
        base = dict(model="fixture", card={field: "known" for field in protocol.CARD})
        trial = dict(base, card=dict(base["card"], effort="x-high"))
        self.assertTrue(protocol.effort_pair(trial, base))
        self.assertFalse(protocol.effort_pair(base, base))
        for key in ("pictures", "drafting", "model_version", "engine_version", "loops"):
            self.assertFalse(protocol.effort_pair(dict(trial, card=dict(trial["card"], **{key:"other"})), base))
        with self.assertRaisesRegex(ValueError, "match"):
            protocol.plan(self.args("--effort-only"))

    def test_inventory_and_plan(self):
        inventory = scope.inventory("all", frontier.PACK)
        self.assertEqual((inventory["trials"], inventory["repeats"]), (24, 1))
        self.assertEqual(set(Counter(t["domain"] for t in inventory["tasks"]).values()), {6})
        self.assertEqual(len(scope.projects("all", True, frontier.PACK)), 4)
        self.assertEqual(len(scope.projects("all", profile="complete")), 88)
        with redirect_stderr(StringIO()), self.assertRaises(SystemExit):
            cli.parse(["run", "old", "--profile", frontier.PACK])
        with redirect_stdout(StringIO()) as out:
            runner.benchmark(self.args("--plan", subset=False))
        plan = json.loads(out.getvalue())
        self.assertTrue(plan["ranked"])
        self.assertEqual(plan["requests_sent"], 0)
        self.assertEqual(plan["round1"]["max_tokens"], 16384)
        self.assertEqual(plan["round2"]["deadline_s"], 360)
        self.assertIsNone(plan["round2"]["max_tokens"])
        self.assertEqual(plan["protocol"], protocol.plan(self.args(subset=False, effort="x-high"))[0]["protocol_id"])
        self.assertFalse(self.sent)
        self.assertFalse(list(self.home.iterdir()))

    def test_config_plan_equals_explicit_flags_and_has_no_requests(self):
        path = self.home/"example.local.json"
        fields = dict(model="fixture", model_name="<test>", model_version="Q5", effort="high",
                      loops="off", pictures="on", drafting="DFlash", strata_version="1", engine_version="2",
                      base_url="http://127.0.0.1:47831/v1", transport="direct", context=131072)
        write_json(path, fields)
        args = cli.parse(["benchmark", "test", "--config", str(path), "--plan"])
        self.assertEqual(protocol.plan(args), protocol.plan(self.args(subset=False)))
        with redirect_stdout(StringIO()) as out:
            runner.benchmark(args)
        result = json.loads(out.getvalue())
        self.assertEqual((result["ranked"], result["smoke"], result["projects"], result["requests_sent"]),
                         (True, False, 24, 0))
        self.assertFalse(self.sent)
        self.assertEqual(list(self.home.iterdir()), [path])

    def test_csv_alone_recreates_card_and_session_revision(self):
        self.queue = [answer(self.task, False), answer(self.task)]
        rev = dict(commit="a"*40, dirty=True, release_sha256="b"*64)
        with patch.object(runner.provenance, "revision", return_value=rev):
            runner.benchmark(self.args())
        m, _, stats = report.load(self.folder)
        self.assertEqual(stats["framework_version"], m["protocol"]["version"])
        self.assertEqual(stats["revisions"], [rev])
        source = self.home/"standalone.csv"
        before = (self.folder/"complete.json").read_bytes()
        csv_report.export_csv(self.folder, source)
        self.assertEqual(source.read_bytes(), (self.folder/"trials.csv").read_bytes())
        self.assertEqual(before, (self.folder/"complete.json").read_bytes())
        with self.assertRaises(FileExistsError):
            csv_report.export_csv(self.folder, source)
        with self.assertRaisesRegex(ValueError, "outside"):
            csv_report.export_csv(self.folder, self.folder/"new.csv")
        run = csv_report.read_trials(source)
        for k in ("domains", "overall", "card", "elapsed_s", "requests", "telemetry", "revisions", "completion_tokens"):
            self.assertEqual(run[k], stats[k])
        dest = self.home/"score.html"
        csv_report.export(source, dest)
        original = (self.folder/"report.html").read_text()
        self.assertIn("Git aaaaaaaaaaaa (modified)", original)
        self.assertIn("a"*40, original)
        # Preview and sealed scorecards differ only in the evidence label and its short heading.
        preview = dest.read_text()
        self.assertIn("CSV preview · evidence unverified", preview)
        self.assertEqual(original, preview.replace("CSV preview · evidence unverified", "Unranked smoke")
                         .replace("CSV preview", "Unranked smoke"))
        source.write_text(source.read_text().replace('""projects"":1', '""projects"":2'))
        with self.assertRaisesRegex(ValueError, "Incomplete project set"):
            csv_report.read_trials(source)

    def test_success_skips_second_round_and_seals_results(self):
        self.queue = [answer(self.task)]
        runner.benchmark(self.args())
        m, rows, stats = report.load(self.folder)
        self.assertEqual(len(self.sent), 1)
        self.assertEqual(self.sent[0][1]["max_tokens"], 16384)
        self.assertEqual(stats["overall"]["eligible"], 0)
        self.assertEqual(stats["expand_next"], [])
        self.assertIsNone(rows[0]["round2_s"])
        self.assertEqual(set(m["card"]), set(protocol.CARD))
        self.assertEqual(stats["seed_unreported"], 1)
        self.assertGreaterEqual(stats["active_s"], rows[0]["round1_s"])
        self.assertTrue(monitor.snapshot(self.folder, details=True)["verified"])
        with zipfile.ZipFile(str(self.folder)+".zip") as z:
            self.assertIsNone(z.testzip())
        page = (self.folder/"report.html").read_text()
        self.assertNotIn("<test>", page)
        self.assertNotIn(answer(self.task), page)
        self.assertIn('aria-label="Final 1/1 (100%)"', page)
        self.assertIn("No recovery needed", page)
        self.assertNotIn("0/0", page)
        with self.assertRaises(ValueError):
            runner.benchmark(self.args("--resume"))
        (self.folder/"report.html").write_text("changed")
        with self.assertRaises(ValueError):
            report.load(self.folder)

    def test_repairs_share_deadline_prior_and_unique_seeds(self):
        bad, good = answer(self.task, False), answer(self.task)
        self.queue = [bad, bad, good]
        runner.benchmark(self.args())
        _, rows, stats = report.load(self.folder)
        self.assertEqual(stats["overall"]["recovered"], 1)
        page = (self.folder/"report.html").read_text()
        self.assertIn("0/1 budgeted (0%)", page)
        self.assertIn("1/1 recovered (100%)", page)
        self.assertEqual(len(self.sent), 3)
        self.assertEqual(len({b["seed"] for _, b in self.sent}), 3)
        self.assertLess(self.sent[2][0], self.sent[1][0])
        for _, body in self.sent[1:]:
            self.assertNotIn("max_tokens", body)
            self.assertEqual(body["messages"][1]["content"], bad)
            self.assertIn("Development check failed", body["messages"][-1]["content"])
        self.assertGreater(rows[0]["round2_s"], 0)
        self.assertAlmostEqual(stats["generation_s"], rows[0]["round1_model_s"]+rows[0]["round2_model_s"])

    def test_hidden_miss_has_only_generic_review_prompt(self):
        self.fake = mock_worker([self.task], hidden_miss=True)
        self.queue = [answer(self.task), Deadline()]
        runner.benchmark(self.args())
        self.assertEqual(len(self.sent), 2)
        prompt = self.sent[1][1]["messages"][-1]["content"]
        self.assertTrue(prompt.startswith("Review your solution"))
        self.assertNotIn("Arguments", prompt)
        self.assertNotIn("hidden", prompt)
        self.assertEqual(report.load(self.folder)[2]["overall"]["final"], 0)
        page = (self.folder/"report.html").read_text()
        self.assertIn('aria-label="Final 0/1 (0%)"', page)
        self.assertIn("Time per solve</dt><dd>—</dd>", page)

    def test_late_answer_discarded(self):
        clock = [0.]

        def late():
            clock[0] += 361
            return answer(self.task)

        self.queue = [answer(self.task, False), late]
        with patch.object(runner.time, "monotonic", side_effect=lambda: clock[0]):
            runner.benchmark(self.args())
        _, rows, stats = report.load(self.folder)
        self.assertEqual(stats["overall"]["final"], 0)
        self.assertEqual(rows[0]["requests"]["2"]["status"], "generation_timeout")
        self.assertEqual(self.worker.call_count, 1)

    def test_resume_expired_window_and_detect_checkpoint_edit(self):
        self.queue = [answer(self.task, False), InfrastructureError("interrupted")]
        with self.assertRaises(InfrastructureError):
            runner.benchmark(self.args())
        path = self.folder/"answers"/"PY-046.json"
        saved = read(path)
        edited = read(path)
        edited["project"]["attempts"][0]["seed"] = -1
        edited["digest"] = fingerprint(edited["project"])
        write_json(path, edited)
        with self.assertRaisesRegex(ValueError, "seed"):
            protocol.plan(self.args("--resume"))
        write_json(path, saved)
        with self.assertRaisesRegex(ValueError, "differs"):
            protocol.plan(self.args("--resume", effort="different"))
        with patch.object(runner.time, "time", return_value=saved["project"]["repair_started"]+420):
            runner.benchmark(self.args("--resume"))
        self.assertEqual(len(self.sent), 2)
        self.assertEqual(report.load(self.folder)[2]["sessions"], 2)

    def test_resume_reuses_ungraded_response(self):
        self.queue = [answer(self.task)]
        with patch.object(attempt, "grade", side_effect=InfrastructureError("worker down")):
            with self.assertRaises(InfrastructureError):
                runner.benchmark(self.args())
        self.assertEqual(monitor.snapshot(self.folder)["saved"], 0)
        runner.benchmark(self.args("--resume"))
        self.assertEqual(len(self.sent), 1)
        self.assertEqual(report.load(self.folder)[2]["overall"]["round1"], 1)

    def test_challenge_five_sealed_run_csv_and_repair(self):
        self.collection_roundtrip("challenge-5", "Challenge 5", "CP-060")

    def test_challenge_six_sealed_run_csv_and_repair(self):
        self.collection_roundtrip("challenge-6", "Challenge 6", "CP-068")

    def test_corrected_pipeline_roundtrip(self):
        self.collection_roundtrip("challenge-6.1", "Challenge 6.1", "CP-068")

    def test_systems_roundtrip(self):
        self.collection_roundtrip("challenge-7", "Challenge 7", "CP-078")

    def test_interaction_pilot_roundtrip(self):
        self.collection_roundtrip("challenge-8-pilot", "Challenge 8 pilot", "CP-082", ranked=False)

    def test_composition_roundtrip(self):
        self.collection_roundtrip("challenge-8", "Challenge 8", "CP-090")

    def test_composition_revised_roundtrip(self):
        self.collection_roundtrip("challenge-8.1", "Challenge 8.1", "CP-090")

    def test_pilot_retries_share_five_minutes(self):
        self.enterContext(patch.object(protocol, "COLLECTION_RUNS", self.home))
        args = self.args("--profile", "challenge-9-pilot")
        _, folder, _ = protocol.plan(args)
        t, = scope.projects("python", True, args.profile)
        self.fake = mock_worker([t])
        now = [0.]

        def repair():
            now[0] += 190.
            return answer(t, False)

        def late():
            now[0] += 110.
            return answer(t)

        self.queue = [answer(t, False), repair, late]
        with patch.object(runner.time, "monotonic", side_effect=lambda: now[0]):
            runner.benchmark(args)
        self.assertEqual([timeout for timeout, _ in self.sent], [360, 300, 110])
        _, rows, _ = report.load(folder)
        self.assertEqual(rows[0]["requests"]["3"]["status"], "generation_timeout")
        self.assertEqual(rows[0]["assisted"]["status"], "deadline")
        path = folder/"answers"/(t.id+".json")
        edited = read(path)
        edited["project"]["attempts"][1]["timeout_s"] = 360
        edited["digest"] = fingerprint(edited["project"])
        write_json(path, edited)
        with self.assertRaisesRegex(ValueError, "Changed deadline"):
            report.load(folder)

    def test_pilot_resume_at_five_minutes(self):
        self.enterContext(patch.object(protocol, "COLLECTION_RUNS", self.home))
        args = self.args("--profile", "challenge-9-pilot")
        _, folder, _ = protocol.plan(args)
        t, = scope.projects("python", True, args.profile)
        self.fake = mock_worker([t])
        self.queue = [answer(t, False), InfrastructureError("interrupted")]
        with self.assertRaises(InfrastructureError):
            runner.benchmark(args)
        started = read(folder/"answers"/(t.id+".json"))["project"]["repair_started"]
        with patch.object(runner.time, "time", return_value=started+305):
            runner.benchmark(self.args("--profile", "challenge-9-pilot", "--resume"))
        self.assertEqual(len(self.sent), 2)
        _, rows, stats = report.load(folder)
        self.assertEqual(stats["sessions"], 2)
        self.assertEqual(rows[0]["assisted"]["status"], "deadline")

    def test_stress_pilot_roundtrip(self):
        self.collection_roundtrip("challenge-9-pilot", "Challenge 9 pilot", "CP-094", ranked=False)

    def test_revision_roundtrip(self):
        self.collection_roundtrip("challenge-9-pilot-r2", "Challenge 9 pilot revision 2", "CP-098", ranked=False)

    def test_clarified_revision_roundtrip(self):
        self.collection_roundtrip("challenge-9-pilot-r2.1", "Challenge 9 pilot revision 2.1", "CP-098", ranked=False)

    def collection_roundtrip(self, pack, title, example, *, ranked=True):
        total = 16 if pack in ("challenge-9-pilot","challenge-9-pilot-r2","challenge-9-pilot-r2.1") else 32 if ranked else 8
        self.enterContext(patch.object(protocol, "COLLECTION_RUNS", self.home))
        items = scope.projects("all", profile=pack)
        tasks = {t.id: t for t in items}
        args = self.args("--profile", pack, subset=False, label="full")
        m, folder, archive = protocol.plan(args)
        self.assertEqual(folder.parent, self.home/pack)
        order = [tasks[k] for k, _ in m["protocol"]["schedule"]]
        self.queue = [answer(order[0])] + [answer(t) for t in order]
        normal, first = mock_worker(items), mock_worker([order[0]], hidden_miss=True)
        self.fake = lambda job: (first if len(self.sent) == 1 else normal)(job)
        runner.benchmark(args)
        self.assertTrue(archive.exists())
        self.assertEqual(len(self.sent), total + 1)
        self.assertTrue(self.sent[1][1]["messages"][-1]["content"].startswith("Review your solution"))
        _, _, stats = report.load(folder)
        portable = csv_report.read_trials(folder/"trials.csv")
        if pack in ("challenge-7", "challenge-8-pilot", "challenge-8", "challenge-8.1", "challenge-9-pilot", "challenge-9-pilot-r2", "challenge-9-pilot-r2.1"):
            self.assertEqual(stats["attempt_outcomes"]["round1"], {"pass": total - 1, "wrong_answer": 1})
            self.assertEqual(stats["attempt_outcomes"]["last_attempt"], {"pass": total})
            self.assertIn(f"Last attempt outcomes · pass {total}", report.lines(stats))
        if pack in ("challenge-6", "challenge-6.1", "challenge-7", "challenge-8-pilot", "challenge-8", "challenge-8.1", "challenge-9-pilot", "challenge-9-pilot-r2", "challenge-9-pilot-r2.1"):
            text = report.lines(stats)
            self.assertIn("Round 1 perfect domains", text)
            self.assertIn("Final perfect domains · C++, Graphics, Python, Vision", text)
        for run in (stats, portable):
            self.assertEqual(run["ranked"], ranked)
            self.assertEqual(run["pack"], pack)
            self.assertEqual(run["hidden_rejections"], 1)
            totals = run["overall"]
            self.assertEqual((totals["round1"],totals["recovered"],totals["final"]), (total - 1, 1, total))
        page = (folder/"report.html").read_text()
        limit = 300 if pack in ("challenge-9-pilot","challenge-9-pilot-r2","challenge-9-pilot-r2.1") else 360
        self.assertEqual(self.sent[0][0], 360)
        self.assertLessEqual(self.sent[1][0], limit)
        for html in (page, view.render(dict(runs=[portable],csv=True))):
            self.assertIn(f"{limit} s per miss", html)
            self.assertIn(f"{limit}-second recovery window", html)
        self.assertIn(f"Round 1 {total-1}/{total}", page)
        self.assertIn(f"Final {total}/{total}", page)
        self.assertIn("Development passes rejected by hidden checks 1", page)
        self.assertIn(title, view.render(dict(runs=[portable],csv=True)))
        copy = self.home/"other.csv"
        copy.write_bytes((folder/"trials.csv").read_bytes())
        paired = csv_report.compare([folder/"trials.csv", copy])
        if ranked:
            self.assertEqual(list(paired["paired"]["domain_sizes"].values()), [8]*4)
        else:
            self.assertNotIn("paired", paired)
            self.assertIn("Unranked pilot", page)
            self.assertIn(title, view.render(paired))
        self.assertIn('value="direct" checked', view.render(paired))
        copy.write_text(copy.read_text().replace(example, "CP-052"))
        with self.assertRaisesRegex(ValueError, title+" scope"):
            csv_report.read_trials(copy)
        matched = self.args("--profile", pack, "--match", str(folder), subset=False, label="next")
        self.assertEqual(protocol.plan(matched)[0]["protocol_id"], m["protocol_id"])

    def test_pilot_evidence_csv_and_match(self):
        self.enterContext(patch.object(protocol, "PILOT_RUNS", self.home/pilot.PACK))
        items = pilot.suite()
        tasks = {t.id: t for t in items}
        self.fake = mock_worker(items)
        folders = []
        for label in ("one", "two"):
            match = ["--match", str(folders[0])] if folders else []
            args = self.args("--profile", pilot.PACK, *match, subset=False, label=label)
            m, folder, archive = protocol.plan(args)
            self.assertEqual(folder.parent, self.home/pilot.PACK)
            self.queue = [answer(tasks[key]) for key, _ in m["protocol"]["schedule"]]
            runner.benchmark(args)
            self.assertTrue(archive.exists())
            self.assertEqual(report.load(folder)[2]["overall"]["final"], 8)
            stats = csv_report.read_trials(folder/"trials.csv")
            self.assertFalse(stats["ranked"])
            self.assertEqual(stats["pack"], pilot.PACK)
            self.assertIn("Challenge 5 pilot", (folder/"report.html").read_text())
            folders.append(folder)
        self.assertEqual(len(self.sent), 16)
        compare = report.comparison(folders)
        self.assertNotIn("paired", compare)
        self.assertIn("Challenge 5 pilot", view.render(compare))
        with self.assertRaises(ValueError):
            protocol.plan(self.args("--match", str(folders[0]), subset=False))
        with self.assertRaises(ValueError):
            audit.run(folders[0])

    def test_audit_sealed_run_and_immutable_worker(self):
        items = frontier.suite()
        self.fake = mock_worker(items)
        tasks = {t.id: t for t in items}
        args = self.args(subset=False)
        m, folder, _ = protocol.plan(args)
        self.queue = [answer(tasks[key]) for key, _ in m["protocol"]["schedule"]]
        runner.benchmark(args)
        before = (folder/"complete.json").read_bytes()
        self.worker.reset_mock()
        result = audit.run(folder)
        self.assertEqual((result["development_passes"], result["withheld_rejections"]), (24, 0))
        with patch.object(evaluate, "image_id", return_value="sha256:"+"f"*64), self.assertRaises(ValueError):
            audit.run(folder, replay=True)
        self.worker.assert_not_called()
        self.fake = mock_worker(audit.probes().values())
        with patch.object(audit, "check_controls") as check:
            replay = audit.run(folder, replay=True)
            self.assertEqual(check.call_count, 16)
        self.assertEqual(self.worker.call_count, 24)
        self.assertEqual(len(replay["replay"]), 16)
        self.assertTrue(all(r["status"] == "pass" for r in replay["replay"].values()))
        self.assertEqual(before, (folder/"complete.json").read_bytes())
        self.assertEqual(report.load(folder)[0], m)
        (folder/"complete.json").write_text("{}")
        with self.assertRaises(ValueError):
            audit.run(folder, replay=True)
        self.assertEqual(self.worker.call_count, 24)

    def test_full_match_and_all_contestants(self):
        items = frontier.suite()
        self.fake = mock_worker(items)
        tasks = {t.id:t for t in items}
        m = protocol.plan(self.args(subset=False))[0]
        folders = []
        for label in ("first", "second", "third"):
            self.queue = [answer(tasks[key]) for key, _ in m["protocol"]["schedule"]]
            match = ["--match", str(folders[0])] if folders else []
            if label == "third":
                runner.benchmark(self.args(*match, "--effort-only", subset=False, label=label, effort="x-high"))
            else:
                runner.benchmark(self.args(*match, subset=False, label=label))
            folders.append(self.home/(label+"-all-projects"))
        self.assertEqual(len(self.sent), 72)
        page = self.home/"compare.html"
        report.export(folders, page)
        data = read(page.with_suffix(".json"))
        self.assertEqual(len(data["runs"]), 3)
        self.assertEqual(data["effort_pairs"], [[0,2],[1,2]])
        self.assertEqual(len(data["paired"]["stages"]["direct"]["pairs"]), 3)
        self.assertEqual(len(data["runs"][0]["expand_next"]), 4)
        html = page.read_text(encoding="utf-8")
        self.assertIn('<span class="letter">C</span>', html)
        self.assertIn("<small>Effort</small>", html)
        self.assertEqual(html.count('class="assisted taskmarks"'), 3*24)
        self.assertEqual(html.count('class="forest"'), 6)
        files = [folder/"trials.csv" for folder in folders]
        portable = csv_report.compare(files)
        self.assertEqual(portable["paired"], data["paired"])
        csv_report.export(files, self.home/"preview.html")
        preview = (self.home/"preview.html").read_text(encoding="utf-8")
        self.assertIn("CSV preview · evidence unverified", preview)
        self.assertEqual(preview.count('class="domain"'), 4)
        self.assertEqual(preview.count('class="vx-strip"'), 3)
        self.assertEqual(preview.split('<section id="speed">')[1].split('</section>')[0],
                         html.split('<section id="speed">')[1].split('</section>')[0])
        self.assertEqual(preview.count('class="assisted taskmarks"'), 3*24)
        self.assertIn("All solved", preview)
        with self.assertRaises(ValueError):
            report.export(folders, page)
        with self.assertRaises(ValueError):
            protocol.plan(self.args("--match", str(folders[0])))
