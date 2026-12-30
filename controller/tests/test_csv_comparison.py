"""Portable report comparisons use only the CSV, independent of evidence folders."""
import csv
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from tools import report, scorecard


class Comparison(unittest.TestCase):
    def setUp(self):
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.rows = [["CP-041", "pass", 4, 0, "", "pass", 3, 4, 3, ""],
                     ["CG-045", "truncated", 7, 2, 8, "pass", 12, 15, 6, 6],
                     ["PY-043", "build_error", 2, 0, 360, "deadline", 1, 362, 1, 0]]

    def source(self, name, rows=None, *, legacy=False, **changes):
        rows = rows or self.rows
        path = self.home/name
        path.parent.mkdir(parents=True, exist_ok=True)
        data = dict(label=path.stem, model="model", card={"model_name": name, "context": 131072},
                    protocol="a"*64, projects=len(rows), sessions=1, active_s=380, elapsed_s=390,
                    telemetry={}, revisions=[None], ranked=False, smoke=False)
        data.update(changes)
        with path.open("w", newline="", encoding="utf-8-sig") as file:
            writer = csv.writer(file)
            writer.writerow(report.COLUMNS if legacy else report.PORTABLE)
            for i, row in enumerate(rows):
                extra = [report.DOMAINS[row[0][:2]], json.dumps(data) if not i else ""]
                writer.writerow(row if legacy else [*row, *extra])
        return path

    def cli(self, *args, status=0):
        result = subprocess.run([sys.executable, "-B", report.__file__, *args], cwd=self.home,
                                text=True, capture_output=True)
        self.assertEqual(result.returncode, status, result.stderr)
        self.assertNotIn("Traceback", result.stderr)
        return result

    def test_command_preserves_order_and_joins_shuffled_project_ids(self):
        a = self.source("alpha run.csv")
        b = self.source("beta.csv", self.rows[::-1])
        c = self.source("gamma.csv", [self.rows[1], self.rows[0], self.rows[2]])
        inputs = {p: p.read_bytes() for p in (c, a, b)}
        self.cli("--compare", c, a, b, "--out", "my comparison.html")
        html = (self.home/"my comparison.html").read_text(encoding="utf-8")
        self.assertEqual(inputs, {p: p.read_bytes() for p in inputs})
        self.assertLess(html.index("gamma.csv"), html.index("alpha run.csv"))
        self.assertLess(html.index("alpha run.csv"), html.index("beta.csv"))
        for mark in ("CSV preview · evidence unverified", 'class="letter">C<', "66.7%",
                     "1/2</strong> misses fixed", "2 retries", "Final score 2/3 (66.7%)"):
            self.assertIn(mark, html)
        self.assertEqual(html.count('class="assisted taskmarks"'), 9)
        self.assertEqual(html.count('class="forest"'), 6)
        project = html.split('class="projectid">CG-045</span>')[1].split('</div>')[0]
        self.assertEqual(project.count('tile recovery'), 3)
        self.assertEqual(project.count('15.00 s'), 3)
        self.assertNotIn("Official", html)

    def test_default_destination_old_files_and_missing_data(self):
        a = self.source("first/trials.csv", legacy=True)
        b = self.source("second/trials.csv", legacy=True)
        self.cli("--compare", a, b)
        html = (self.home/"reports"/"comparison.html").read_text(encoding="utf-8")
        for value in ("Protocol unknown", "Legacy CSV", "Project time", "first", "second"):
            self.assertIn(value, html)
        self.assertNotIn("Matched protocol", html)
        self.assertNotIn("paired project resamples", html)
        mixed = report.compare([a, self.source("third.csv")])
        self.assertNotIn("paired", mixed)
        self.assertIn("Protocol unknown", scorecard.render(mixed))

    def test_mismatch_and_duplicate_rejected_before_output(self):
        a = self.source("a.csv")
        b = self.source("b.csv")
        dest = self.home/"results"/"report.html"
        for inputs, message in [
            ([a], "2 to 26"), ([a]*27, "2 to 26"), ([a, b, a], "different CSV"),
            ([a, self.source("other.csv", self.rows[:2])], "Project IDs"),
            ([a, self.source("extra.csv", [*self.rows[:2], ["CV-042", *self.rows[-1][1:]]])], "Project IDs"),
            ([a, self.source("old.csv", legacy=True), self.source("p.csv", protocol="b"*64)], "protocols"),
            ([a, self.source("s.csv", smoke=True)], "scopes"),
            ([a, self.source("c.csv", card=dict(context=32768))], "Context"),
        ]:
            with self.subTest(message=message), self.assertRaisesRegex(ValueError, message):
                report.export(inputs, dest)
            self.assertFalse(dest.parent.exists())

    def test_cli_errors_and_output_protections(self):
        a, b = self.source("a.csv"), self.source("b.csv")
        for flags in ([], ["--compare"], ["--compare", a], [a, "--compare", a, b],
                      ["--compare", a, a], ["--compare", a, b, "--out", a]):
            self.cli(*flags, status=2)
        out = self.home/"original.html"
        out.write_text("unchanged")
        with self.assertRaises(FileExistsError):
            report.export([a, b], out)
        self.assertEqual(out.read_text(), "unchanged")
        (self.home/"manifest.json").touch()
        with self.assertRaisesRegex(ValueError, "outside"):
            report.export([a, b], self.home/"nested"/"out.html")

    def test_all_pass_none_pass_no_retries_and_independent_pair_direction(self):
        passed = self.source("pass.csv", [self.rows[0]], completion_tokens=300)
        missed = self.source("miss.csv", [["CP-041", *self.rows[-1][1:]]],
                             sessions=2, revisions=[None, dict(commit="a"*40, release_sha256="b"*64)],
                             completion_tokens=0)
        page = scorecard.render(report.compare([passed, missed]))
        for val in ("No recovery needed", "All solved", "−100 <small>pp</small>", "0 / 0 / 1",
                    "Interrupted run", "Session 2 commit", "a"*40, "Session 2 release SHA-256", "b"*64,
                    "0/1 (0%)", "1/1 (100%)", "300", "100.0 tok/s"):
            self.assertIn(val, page)
        self.assertNotIn("0/0", page)
        self.assertNotIn("nan%", page)
        self.assertNotIn("inf%", page)

    def test_four_configurations_and_untrusted_fields(self):
        unsafe = '"><script>alert(1)</script><img src=x>'
        paths = [self.source(f"{i}.csv", card=dict(model_name=unsafe, effort=e, loops=loop),
                             label=unsafe, framework_version=unsafe, model_version=unsafe)
                 for i,(e,loop) in enumerate([("high","off"), ("x-high","off"),
                                             ("high","on"), ("x-high","on")])]
        page = scorecard.render(report.compare(paths))
        for needle in ('class="letter">D<', "X-High", "Loops on", "Loops off", "&lt;script&gt;",
                       "default-src 'none'", 'name="color-scheme" content="dark"'):
            self.assertIn(needle, page)
        self.assertEqual(page.count('class="forest"'), 12)
        self.assertEqual(page.count('class="modelhead"'), 4)
        self.assertNotIn("<script", page)
        self.assertNotIn("<img", page)
        self.assertNotIn("<link", page)
