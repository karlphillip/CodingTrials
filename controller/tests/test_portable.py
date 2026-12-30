"""Portable two-round inputs and reports. No worker, network or live generation."""
from contextlib import redirect_stderr
import csv
from io import StringIO
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from controller import __main__ as cli
from tools import provenance, report, scorecard


class Settings(unittest.TestCase):
    def setUp(self):
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.file = self.home/"fixture settings.local.json"
        self.card = dict(model="fixture", model_version="Q5", effort="high", drafting="DFlash",
                         loops="off", pictures="off", strata_version="1", engine_version="2",
                         context=131072, base_url="http://127.0.0.1:47831/v1")
        self.file.write_text(json.dumps(self.card), encoding="utf-8-sig")
        self.flags = ["benchmark", "Example", "--config", str(self.file)]

    def test_precedence_and_defaults(self):
        with patch.dict(os.environ, {"LEB_MODEL": "elsewhere", "LEB_CONTEXT": "32",
                                     "LEB_TRANSPORT": "direct"}):
            args = cli.parse([*self.flags, "--effort", "x-high"])
            self.assertEqual((args.model, args.context, args.effort), ("fixture", 131072, "x-high"))
            self.assertEqual((args.profile, args.domain, args.transport), ("challenge-4", "all", "direct"))
            self.assertFalse(args.smoke or args.resume or args.plan)
            inspect = cli.parse(["inspect", "--config", str(self.file)])
            self.assertEqual((inspect.model, inspect.context), ("fixture", 131072))
            self.assertFalse(hasattr(inspect, "effort"))

    def test_bad_settings_fail_before_discovery(self):
        with patch("tools.operations.discover") as discover:
            for field, value in [("api_key", "private-value"), ("smoke", True), ("max_tokens", 4),
                                 ("context", True), ("loops", "yes"), ("effort", None)]:
                self.file.write_text(json.dumps(dict(self.card, **{field:value})))
                with self.subTest(field=field), redirect_stderr(StringIO()) as err, self.assertRaises(SystemExit):
                    cli.parse(self.flags)
                self.assertNotIn("private-value", err.getvalue())
            for data in ('{"model":"a","model":"b"}', "{}", "[]"):
                self.file.write_text(data)
                with redirect_stderr(StringIO()), self.assertRaises(SystemExit):
                    cli.parse(self.flags)
            discover.assert_not_called()

    def test_revision_without_git_and_both_hash_lengths(self):
        (self.home/"SHA256SUMS").write_text("fixture")
        unknown = provenance.revision(self.home)
        self.assertIsNone(unknown["commit"])
        self.assertEqual(len(unknown["release_sha256"]), 64)
        (self.home/".git").touch()
        for head, changes in (("a"*40, ""), ("b"*64, " M README.md")):
            with patch.object(subprocess, "check_output", side_effect=[str(self.home), head, changes]):
                rev = provenance.revision(self.home)
            self.assertEqual((rev["commit"], rev["dirty"]), (head, bool(changes)))
        with patch.object(subprocess, "check_output", side_effect=FileNotFoundError):
            self.assertEqual(provenance.revision(self.home), unknown)


class PortableReport(unittest.TestCase):
    def setUp(self):
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.source = self.home/"trials.csv"
        self.rows = [["PY-041", "pass", "4", "0", "", "pass", "3", "4", "3", ""],
                     ["CG-046", "truncated", "7", "2", "8", "pass", "12", "15", "6", "6"],
                     ["CP-043", "build_error", "2", "0", "360", "deadline", "1", "362", "1", "0"]]

    def write(self, rows):
        with self.source.open("w", newline="", encoding="utf-8-sig") as f:
            csv.writer(f).writerows([report.COLUMNS, *rows])

    def test_old_csv_no_unavailable_values_invented(self):
        self.write(self.rows)
        subprocess.run([sys.executable, "-B", report.__file__, self.source], cwd=self.home, check=True,
                       stdout=subprocess.PIPE)
        html = (self.home/"reports"/(self.home.name+".html")).read_text(encoding="utf-8")
        for value in ("CSV preview", "2/3 (66.7%)", "1/2 recovered (50%)", "wall clock unavailable",
                      "Git not recorded", "C++", "Graphics", "Python", "5 requests"):
            self.assertIn(value, html)
        self.assertNotIn("Official", html)

    def test_reject_invalid_or_duplicate_trials(self):
        self.write([self.rows[0]]*2)
        with self.assertRaisesRegex(ValueError, "Duplicate"):
            report.read_trials(self.source)
        for column, value in ((0, "test"), (1, "other"), (2, "NaN"), (3, "-1"), (5, "deadline"),
                              (6, "inf"), (7, "5"), (9, "0")):
            row = self.rows[0].copy()
            row[column] = value
            self.write([row])
            with self.subTest(column=column), self.assertRaises(ValueError):
                report.read_trials(self.source)

    def test_protect_existing_files_and_run_directories(self):
        self.write(self.rows)
        dest = self.home/"original.html"
        dest.write_text("unchanged")
        with self.assertRaises(FileExistsError):
            report.export(self.source, dest)
        self.assertEqual(dest.read_text(), "unchanged")
        (self.home/"manifest.json").touch()
        with self.assertRaisesRegex(ValueError, "outside"):
            report.export(self.source, self.home/"copy.html")
        self.assertFalse((self.home/"copy.html").exists())

    def test_escape_metadata(self):
        self.write(self.rows)
        run = report.read_trials(self.source)
        run.update(label="<script>", card={"<tag>": "<svg>"}, revisions=[dict(commit="<unsafe>")])
        html = scorecard.render({"runs": [run], "csv":True})
        for value in ("<script>", "<tag>", "<svg>", "<unsafe>"):
            self.assertNotIn(value, html)

    def test_single_report_links_match_each_project_and_do_not_load_external_assets(self):
        self.write(self.rows)
        page = scorecard.render({"runs": [report.read_trials(self.source)], "csv": True})
        self.assertIn('name="color-scheme" content="dark"', page)
        self.assertIn("default-src 'none'", page)
        self.assertNotIn("<script", page)
        self.assertNotIn("<link", page)
        self.assertIn("Final score 2/3 (66.7%)", page)
        self.assertIn('style="--projects:3"', page)
        for row, style in zip(self.rows, ("first", "recovery", "miss")):
            key = row[0]
            self.assertIn(f'<path class="{style}"', page)
            self.assertIn(f'<tr id="{key}" class="r-{style}"', page)
            self.assertIn(f'href="#{key}" class="stamp {style}"', page)
            self.assertIn(f'class="barlink {style}"', page)
            self.assertIn(f'id="show-{style}"', page)
        self.assertLess(page.index('id="CP-043"'), page.index('id="PY-041"'))
        self.assertIn('data-title="Round 2">360.00 s', page)
        self.assertIn('data-title="Retries">0', page)
        self.assertIn("Build error", page)
        self.assertIn("Truncated", page)
        self.assertIn("Deadline", page)

    def test_zero_seconds_single_project_and_no_recovery(self):
        self.write([["PY-041", "pass", "0", "0", "", "pass", "0", "0", "0", ""]])
        page = scorecard.render({"runs": [report.read_trials(self.source)], "csv": True})
        self.assertIn('aria-label="Final score 1/1 (100%)"', page)
        self.assertIn("No recovery needed", page)
        self.assertIn("All projects solved", page)
        self.assertNotIn('href="#show-miss"', page)
        self.assertIn('data-title="Round 2">—', page)
        self.assertIn("wall clock unavailable", page)
        self.assertNotIn("0/0", page)

    def test_interrupted_session_and_partial_measurements(self):
        self.write(self.rows)
        run = report.read_trials(self.source)
        run.update(interrupted=True, sessions=2, elapsed_s=450, active_s=378,
                   framework_version="5.0.0", telemetry={"peak_used_mib": 1024, "peak_gpu_w": 0},
                   revisions=[None, dict(commit="a"*64, dirty=True, release_sha256="b"*64)])
        page = scorecard.render({"runs": [run], "csv": True})
        self.assertIn("Interrupted run", page)
        self.assertIn("CodingTrials 5.0.0 · Git unknown, aaaaaaaaaaaa (modified)", page)
        self.assertIn("b"*64, page)
        self.assertIn("225.0 s", page)
        self.assertIn("1.0 <span>GiB", page)
        self.assertIn("0.0 <span>W", page)
        self.assertIn("Peak GPU temperature</dt><dd>—", page)
