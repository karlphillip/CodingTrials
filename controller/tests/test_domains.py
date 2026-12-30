"""End-to-end fixtures never execute model output or contact a live provider."""

import csv
import io
import json
import os
import re
import shutil
import subprocess
import tempfile
import unittest
import zipfile
from contextlib import redirect_stderr, redirect_stdout
from html.parser import HTMLParser
from pathlib import Path
from unittest.mock import patch

from bench.tasks import fingerprint
from controller import __main__ as cli
from controller import comparison, dashboard, protocol, report, runner, scope
from engineering import evaluate, run, transport
from controller.tests.test_lab import answer, mock_reply, mock_worker
from controller.tests.test_core import IMAGE, fixture_receipt
from tools import operations
from controller.core import protocol as pack


class DashboardPage(HTMLParser):
    """Read the rendered fixture without executing code from the page."""

    def __init__(self):
        super().__init__()
        self.ids = []
        self.scripts = []
        self.in_script = False

    def handle_starttag(self, tag, attrs):
        if "id" in dict(attrs):
            self.ids.append(dict(attrs)["id"])
        if tag == "script":
            self.in_script = True
            self.scripts.append("")

    def handle_data(self, data):
        if self.in_script:
            self.scripts[-1] += data

    def handle_endtag(self, tag):
        if tag == "script":
            self.in_script = False


class Selection(unittest.TestCase):
    def test_domain_is_not_language(self):
        for name, prefix in [("python", "py"), ("cpp", "cp"), ("vision", "cv"), ("graphics", "cg")]:
            with self.subTest(name=name):
                chosen = scope.projects(name)
                self.assertEqual(len(chosen), 16)
                self.assertTrue(all(t.id.startswith(prefix) for t in chosen))
                smoke = scope.projects(name, True)
                self.assertEqual(len(smoke), 1)
                self.assertIn(smoke[0], chosen)
                if name in ("vision", "graphics"):
                    self.assertEqual({t.lang for t in chosen}, {"py", "cpp"})

    def test_catalog_profiles(self):
        for key, n, repeats in [("preview", 64, 3), ("quick", 16, 1),
                                ("standard", 64, 3), ("research", 208, 3), ("pilot", 16, 1)]:
            whole = scope.inventory("all", key)
            domains = scope.CORE if key in ("preview", "quick", "standard") else scope.DOMAINS
            subset = [row for d in domains for row in scope.inventory(d, key)["tasks"]]
            self.assertCountEqual(subset, whole["tasks"])
            self.assertEqual(len({t["id"] for t in subset}), n)
            self.assertEqual(whole["trials"], n*repeats)
            self.assertEqual(whole["runnable"], key == "preview")
        self.assertEqual(scope.inventory("optimization", "research")["projects"], 24)
        with self.assertRaises(ValueError):
            scope.inventory("autonomous", "standard")

    def test_invalid_selection_fails_closed(self):
        with patch.object(operations, "linux_engine") as docker, patch.object(operations, "discover") as net:
            with redirect_stderr(io.StringIO()):
                for value in ("", "visions", "cpp,python", "optimization"):
                    self.assertEqual(cli.main(["run", "X", "--domain", value]), 2)
                with self.assertRaises(SystemExit):
                    cli.main(["run", "X", "--domain", "vision", "--domain", "all"])
            docker.assert_not_called()
            net.assert_not_called()

    def test_offline_listing_and_trusted_controls(self):
        with redirect_stdout(io.StringIO()) as out, patch.object(pack, "control") as control:
            self.assertEqual(cli.main(["list", "--domain", "3D graphics", "--json"]), 0)
            self.assertEqual(json.loads(out.getvalue())["trials"], 48)
            self.assertEqual(cli.main(["native-controls", "--domain", "CV", "--smoke"]), 0)
            control.assert_called_once_with(scope.projects("vision", True)[0], evaluate.NATIVE)


NODE = shutil.which("node")


class Workflow(unittest.TestCase):
    def setUp(self):
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.dict(os.environ, {}, clear=True))
        self.enterContext(patch.object(pack, "RECEIPTS", self.home / "checks"))
        self.enterContext(patch.object(protocol, "RUNS", self.home / "runs"))
        self.enterContext(patch.object(operations, "linux_engine"))
        self.enterContext(patch.object(evaluate, "image_id", return_value=IMAGE))
        self.discover = self.enterContext(patch.object(operations, "discover",
            return_value={"data": [dict(id="fixture", context_length=131072)]}))
        self.enterContext(patch.object(transport, "request", side_effect=AssertionError("network")))
        self.out = self.enterContext(redirect_stdout(io.StringIO()))
        self.path = fixture_receipt()
        self.params = ["--model", "fixture", "--context", "131072", "--gpu", "off",
                       "--base-url", "http://127.0.0.1:8080/v1", "--transport", "direct"]

    def args(self, label, *extra):
        return cli.parse(["run", label, *self.params, *extra])

    def test_operator_guide_plans_and_first_smoke(self):
        guide = operations.ROOT / "docs" / "V4-PROMPTS.md"
        plans = re.findall(r"\| `(run [^`\n]+ --plan)` \| (\d+) × (\d+) \| (\d+)–(\d+) \|",
                           guide.read_text(encoding="utf-8"))
        self.assertEqual(len(plans), 4)
        os.environ.update(LEB_BASE_URL="http://127.0.0.1:8080/v1", LEB_MODEL="fixture",
                          LEB_CONTEXT="131072")
        planned = {}
        for command, projects, repeats, low, high in plans:
            argv = command.split()
            with redirect_stdout(io.StringIO()) as output:
                self.assertEqual(cli.main(argv), 0)
            data = json.loads(output.getvalue())
            self.assertEqual((data["projects"], data["trials"]), (int(projects), int(repeats)))
            self.assertEqual(data["direct_budget"], int(low))
            self.assertEqual(data["direct_budget"] + data["repair_budget"], int(high))
            self.assertEqual(data["requests_sent"], 0)
            planned[data["domain"], data["smoke"]] = (argv, data)
        self.assertEqual(set(planned), {(d, s) for d in ("all", "vision") for s in (True, False)})
        self.discover.assert_not_called()
        self.assertFalse(protocol.RUNS.exists())

        # Follow the documented first run. Remove only the final --plan.
        argv, data = planned["all", True]
        items = scope.projects("all", True)
        replies = {t.prompt(): mock_reply(answer(t)) for t in items}
        worker = mock_worker(items)
        with patch.object(transport, "sample", side_effect=lambda m, msgs: replies[msgs[0]["content"]]) as calls, \
             patch.object(evaluate, "docker", side_effect=lambda packet, image: worker(packet)), \
             patch("controller.core.runner.shutil.which", return_value=None):
            self.assertEqual(cli.main(argv[:-1]), 0)
        self.assertEqual(calls.call_count, 4)
        self.assertEqual(cli.main(["report", data["output"]]), 0)
        folder = Path(data["output"])
        self.assertEqual(report.load(folder)[0]["protocol_id"], data["protocol"])
        self.assertTrue((folder / "report.html").is_file())
        self.assertTrue(folder.with_suffix(".zip").is_file())

    def test_default_and_scoped_plans(self):
        full, folder, _ = protocol.plan(self.args("A"))
        self.assertEqual(protocol.plan(self.args("A", "--domain", "all"))[:2], (full, folder))
        order = full["protocol"]["schedule"]
        self.assertEqual(len(order), 192)
        self.assertEqual(order, [list(k) for k in run.schedule(full)])
        ids = {full["protocol_id"]}
        for domain in scope.CORE:
            m, path, archive = protocol.plan(self.args("A", "--domain", domain))
            ids.add(m["protocol_id"])
            self.assertNotEqual(path, folder)
            want = {x.id for x in scope.projects(domain)}
            self.assertEqual(m["protocol"]["schedule"], [x for x in order if x[0] in want])
            self.assertEqual({t["id"] for t in m["protocol"]["tasks"]}, want)
            self.assertFalse(archive.exists())
        self.assertEqual(len(ids), 5)
        self.assertEqual(protocol.plan(self.args("A", "--domain", "C++")),
                         protocol.plan(self.args("A", "--domain", "cpp")))
        self.assertEqual(cli.main(["run", "A", *self.params, "--domain", "CP", "--plan"]), 0)
        data = json.loads(self.out.getvalue())
        self.assertEqual([data[k] for k in ("domain", "projects", "trials", "direct_budget",
                                          "repair_budget", "requests_sent")], ["cpp", 16, 3, 48, 48, 0])
        self.assertFalse(protocol.RUNS.exists())
        self.discover.assert_not_called()

    def test_schedule_and_domain_are_immutable(self):
        def changed(field, replacement):
            manifest = protocol.plan(self.args("A", "--domain", "vision"))[0]
            p = manifest["protocol"]
            p[field] = replacement(p[field])
            manifest["protocol_id"] = fingerprint(p)
            with self.assertRaises(ValueError):
                protocol.validate(manifest)
        changed("domain", lambda _: "graphics")
        changed("domain", lambda _: "all")
        changed("tasks", lambda ts: ts[:-1] + ts[:1])
        changed("schedule", lambda s: s[:-1])
        changed("schedule", lambda s: s[::-1])

    def test_partial_score_uses_only_selected_trials(self):
        manifest, _, _ = protocol.plan(self.args("Partial", "--domain", "vision"))
        p = manifest["protocol"]
        rows = []
        # Two projects fail all three repeats. A third fails just once.
        ids = [t["id"] for t in p["tasks"]]
        for task, trial in p["schedule"]:
            ok = task not in ids[:2] and (task, trial) != (ids[2], 1)
            grade = dict(solved=ok, passed=28 if ok else 27, total=28,
                         failed_cases=[] if ok else [12], generation_s=1.0,
                         status="pass" if ok else "wrong_answer")
            rows.append(dict(id=task, trial=trial, direct=grade))
        stage = report.stage_stats(manifest, rows, "direct")
        self.assertEqual((stage["solved"], stage["attempts"]), (41, 48))
        self.assertEqual(stage["score"], 85.4167)
        self.assertEqual(stage["reliable_projects"], 13)
        parts = list(report.breakdown(dict(domain="vision", direct=stage, assisted=stage)))
        self.assertEqual(parts, [("Vision", "85.42% (41/48)", "85.42% (41/48)", "13/16")])

    def fixture_run(self, domain, label, fail_first=False, smoke=False, match=None):
        extras = ["--domain", domain] + (["--smoke"] if smoke else [])
        if match:
            extras += ["--match", str(match)]
        items = scope.projects(domain, smoke)
        lookup = {t.prompt(): t for t in items}
        worker = mock_worker(items)
        seen = []

        def respond(m, messages):
            task = lookup[messages[0]["content"]]
            seen.append(task.id)
            return mock_reply(answer(task, not fail_first or len(messages) > 1))

        _, folder, archive = protocol.plan(self.args(label, *extras))
        with patch.object(transport, "sample", side_effect=respond), \
             patch.object(evaluate, "docker", side_effect=lambda packet, image: worker(packet)):
            self.assertEqual(cli.main(["run", label, *self.params, *extras]), 0)
        manifest, rows, stats = report.load(folder)
        self.assertEqual([t.id for t in items], [d["id"] for d in manifest["protocol"]["tasks"]])
        self.assertEqual(set(seen), {t.id for t in items})
        self.assertEqual(len(seen), len(items) * (1 if smoke else 3) * (2 if fail_first else 1))
        self.assertEqual(stats["requests"], len(seen))
        self.assertEqual(stats["assisted"]["score"], 100)
        self.assertEqual(len(rows), len(manifest["protocol"]["schedule"]))
        with zipfile.ZipFile(archive) as saved:
            self.assertIsNone(saved.testzip())
            self.assertEqual(len([s for s in saved.namelist() if "/answers/" in s]), len(seen))
            for name in ("dashboard.json", "report.html"):
                self.assertEqual(saved.read(folder.name + "/" + name), (folder / name).read_bytes())
        return folder, stats

    def test_full_and_single_domain_end_to_end(self):
        full, all_scores = self.fixture_run("all", "Full")
        self.assertEqual(all_scores["requests"], 192)
        self.assertEqual(len(all_scores["direct"]["domains"]), 4)
        self.assertIn("Overall", (full / "report.md").read_text())
        for domain in scope.CORE:
            with self.subTest(domain=domain):
                folder, stats = self.fixture_run(domain, "Focused", fail_first=True)
                title = scope.DOMAINS[domain].title
                self.assertEqual(stats["direct"]["score"], 0)
                self.assertEqual(stats["fixes"], 48)
                self.assertEqual(set(stats["assisted"]["domains"]), {title})
                for name in ("report.md", "report.html"):
                    text = (folder / name).read_text()
                    self.assertIn(title + " only", text)
                    self.assertNotIn("Overall", text)
                with (folder / "trials.csv").open() as fh:
                    csv_rows = list(csv.DictReader(fh))
                self.assertEqual(len(csv_rows), 96)
                self.assertEqual({d["domain"] for d in csv_rows}, {title})
                with self.assertRaisesRegex(ValueError, "Different domains"):
                    report.compare(full, folder)

    def test_match_compare_smoke_and_tamper(self):
        left, _ = self.fixture_run("cpp", "First")
        right, _ = self.fixture_run("cpp", "Second", fail_first=True, match=left)
        page = protocol.comparison_path(right)
        self.assertTrue(page.exists())
        pair_data = json.loads(page.with_suffix(".json").read_text())
        self.assertEqual([r["label"] for r in pair_data["runs"]], ["First", "Second"])
        self.assertEqual([r["direct"]["score"] for r in pair_data["runs"]], [100, 0])
        pair = report.compare(left, right)
        self.assertEqual(pair["domain"], "cpp")
        self.assertEqual(pair["statistics"], pair_data["statistics"])
        self.assertEqual(pair["statistics"]["stages"]["direct"]["pairs"][0]["overall"]["losses"], 16)
        self.assertNotIn("statistics", json.loads((left/"dashboard.json").read_text()))
        self.assertEqual(pair["direct"]["delta_B_minus_A_pp"], -100)
        self.assertEqual(pair["assisted"]["delta_B_minus_A_pp"], 0)
        protocol.plan(self.args("Same", "--domain", "C++", "--match", str(left)))
        for domain in ("all", "python"):
            with self.assertRaisesRegex(ValueError, "Different domains"):
                protocol.plan(self.args("Wrong", "--domain", domain, "--match", str(left)))
        tiny, stats = self.fixture_run("vision", "Smoke", smoke=True)
        self.assertEqual(stats["requests"], 1)
        with self.assertRaisesRegex(ValueError, "Smoke"):
            report.compare(tiny, left)
        (left / "report.md").write_text("changed")
        with self.assertRaisesRegex(ValueError, "evidence changed"):
            report.load(left)

    @unittest.skipUnless(NODE, "Node.js required to exercise the renderer")
    def test_all_run_dashboard(self):
        # Use the four-domain fixture to exercise the radar and the domain bars.
        folder, _ = self.fixture_run("all", "Pilot", smoke=True)
        data = json.loads((folder/"dashboard.json").read_text())
        data["smoke"] = False
        first, = data["runs"]
        data["runs"] = [dict(first, label=label) for label in ("Alpha", "Beta", "Gamma")]
        data["runs"][2]["trials"] = [dict(t, direct=dict(t["direct"], status="wrong_answer"))
                                       for t in first["trials"]]
        data["statistics"] = comparison.analyze(data)
        data["runs"][0]["model"] = '</script><em id="unexpected">A & B</em>'
        data["projects"][0]["title"] = 'Title "quoted" <b>literal</b> & more'
        page = DashboardPage()
        page.feed(dashboard.render(data))
        page.close()
        self.assertNotIn("unexpected", page.ids)
        payload, renderer = page.scripts
        self.assertEqual(renderer, (dashboard.ASSETS / "dashboard.js").read_text(encoding="utf-8"))
        self.assertEqual(json.loads(payload), data)
        script = Path(__file__).with_name("dashboard-check.cjs")
        subprocess.run([NODE, str(script)], input=json.dumps(dict(ids=page.ids, data=data)),
                       text=True, encoding="utf-8", check=True, timeout=15)

    def test_dashboard_privacy_and_integrity(self):
        folder, _ = self.fixture_run("python", "Example", smoke=True)
        sidecar = folder / "dashboard.json"
        data = json.loads(sidecar.read_text())
        self.assertEqual(data["schema"], "codingtrials.dashboard/1")
        self.assertEqual(data["domain"], "python")
        self.assertTrue(data["smoke"])
        run = data["runs"][0]
        self.assertEqual(len(run["trials"]), 1)
        self.assertIsNone(run["peak_mib"])
        self.assertEqual(set(data["projects"][0]), {"id","title","lang","domain","difficulty"})
        for secret in ("127.0.0.1", '"runtime"', '"hardware"', '"prompt"', '"reference"',
                       '"content"', '"baseline_failed"', '"source_digest"'):
            self.assertNotIn(secret, sidecar.read_text())
        page = (folder / "report.html").read_text()
        self.assertEqual(json.loads(page.split('id="data">')[1].split('</script>')[0]), data)
        run["model"] = "</script><p>unexpected</p>"
        encoded = dashboard.render(data)
        self.assertNotIn(run["model"], encoded)
        self.assertEqual(json.loads(encoded.split('id="data">')[1].split('</script>')[0]), data)
        sidecar.write_text("{}")
        with self.assertRaisesRegex(ValueError, "evidence changed"):
            report.load(folder)

    def test_dashboard_export_compatibility_and_collision(self):
        first, _ = self.fixture_run("vision", "One")
        other, _ = self.fixture_run("graphics", "Other")
        smoke, _ = self.fixture_run("vision", "Pilot", smoke=True)
        dest = self.home / "summary.html"
        for pair, message in (([first, first], "Duplicate"), ([first, other], "Incompatible"),
                              ([smoke, first], "unranked")):
            with self.assertRaisesRegex(ValueError, message):
                dashboard.export(pair, dest)
        self.assertFalse(dest.exists())
        self.assertFalse(dest.with_suffix(".json").exists())
        with self.assertRaisesRegex(ValueError, "outside"):
            dashboard.export([first], first / "recreated.html")
        dest.write_text("existing")
        with self.assertRaises(FileExistsError):
            dashboard.export([first], dest)
        self.assertEqual(dest.read_text(), "existing")
        self.assertFalse(dest.with_suffix(".json").exists())
        dest.unlink()
        self.assertEqual(cli.main(["dashboard", str(first), "--out", str(dest)]), 0)
        self.assertEqual(json.loads(dest.with_suffix(".json").read_text()),
                         json.loads((first/"dashboard.json").read_text()))
        with self.assertRaises(FileExistsError):
            dashboard.export([first], dest)

    def test_previous_preview_read_only(self):
        # Create all fixture decisions under the original protocol identity.
        with patch.object(protocol, "VERSION", protocol.PREVIOUS), \
             patch.object(protocol, "code_id", return_value=protocol.PREVIOUS_CODE):
            folder, _ = self.fixture_run("vision", "Old", smoke=True)
            m, rows, _ = report.load(folder)
        with self.assertRaisesRegex(ValueError, "Expected"):
            protocol.validate(m)
        (folder / "dashboard.json").unlink()
        sessions = report.reporting.read_sessions(folder)
        (folder / "complete.json").write_text(json.dumps(report.stamp(folder, m, rows, sessions)))
        dest = self.home / "old.html"
        dashboard.export([folder], dest)
        self.assertFalse((folder / "dashboard.json").exists())
        self.assertEqual(json.loads(dest.with_suffix(".json").read_text())["version"], protocol.PREVIOUS)
        m["protocol"]["code"] = "0"*64
        m["protocol_id"] = fingerprint(m["protocol"])
        with self.assertRaises(ValueError):
            protocol.validate(m, reading=True)

    def test_previous_dashboard_remains_sealed(self):
        with patch.object(protocol, "VERSION", protocol.PRIOR_DASHBOARD), \
             patch.object(protocol, "code_id", return_value=protocol.PRIOR_CODE):
            folder, _ = self.fixture_run("graphics", "Earlier", smoke=True)
        m, rows, stats = report.load(folder)
        self.assertEqual(m["protocol"]["version"], protocol.PRIOR_DASHBOARD)
        self.assertEqual(json.loads((folder / "dashboard.json").read_text()),
                         dashboard.build([(m, rows, stats)]))
        with self.assertRaisesRegex(ValueError, "Expected"):
            protocol.validate(m)
        (folder / "dashboard.json").write_text("{}")
        with self.assertRaisesRegex(ValueError, "evidence changed"):
            report.load(folder)

    def test_v3_dashboard_no_replay(self):
        from controller.core import cli as original, runner as engine
        args = original.parser(Path).parse_args(["run", "Legacy", *self.params, "--smoke"])
        with patch.object(pack, "RUNS", self.home / "legacy"):
            manifest, tasks, folder, _ = pack.plan(args)
        worker = mock_worker(tasks)
        replies = {t.prompt(): mock_reply(answer(t)) for t in tasks}
        with patch.object(transport, "sample", side_effect=lambda m, msgs: replies[msgs[0]["content"]]), \
             patch.object(evaluate, "docker", side_effect=lambda packet, image: worker(packet)):
            engine.execute(manifest, folder, tasks)
        receipt = (folder / "complete.json").read_bytes()
        dest = self.home / "legacy.html"
        with patch.object(evaluate, "docker", side_effect=AssertionError("replay")):
            dashboard.export([folder], dest)
        data = json.loads(dest.with_suffix(".json").read_text())
        self.assertEqual(data["version"], pack.VERSION)
        self.assertEqual(data["runs"][0]["direct"]["solved"], 4)
        self.assertEqual((folder / "complete.json").read_bytes(), receipt)
        self.assertFalse((folder / "dashboard.json").exists())

    def test_resume_reuses_answer_and_refuses_domain_change(self):
        args = self.args("Resume", "--domain", "py", "--smoke")
        manifest, folder, _ = protocol.plan(args)
        t, = scope.projects("python", True)
        worker = mock_worker([t])
        with patch.object(transport, "sample", return_value=mock_reply(answer(t))) as calls:
            with patch.object(evaluate, "docker", side_effect=RuntimeError("interrupted")):
                with self.assertRaisesRegex(RuntimeError, "interrupted"):
                    runner.execute(manifest, folder)
            with self.assertRaisesRegex(ValueError, "same domain"):
                protocol.plan(self.args("Resume", "--domain", "cpp", "--smoke", "--resume"))
            with patch.object(evaluate, "docker", side_effect=lambda packet, image: worker(packet)):
                planned, path, _ = protocol.plan(self.args("Resume", "--domain", "python",
                                                          "--smoke", "--resume"))
                self.assertEqual(runner.execute(planned, path, True)["sessions"], 2)
            calls.assert_called_once()
        with self.assertRaisesRegex(ValueError, "complete"):
            runner.execute(manifest, folder, True)
