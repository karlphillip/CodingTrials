"""Portable throughput stays equivalent to the original request evidence."""
import csv
import json
from pathlib import Path
import tempfile
import unittest

from tools import report, scorecard, speed_charts, throughput


def call(seconds, tokens, status="pass", draft=(10, 4)):
    data = dict(generation_s=seconds, status=status, prompt_tokens=42,
                provider={"unexported": "private-data"}, content="private-response")
    if tokens is not None:
        data["completion_tokens"] = tokens
    if draft:
        data["draft"] = dict(offered=draft[0], accepted=draft[1])
    return data


def project(key, *calls):
    first = calls[0]["generation_s"]
    second = sum(c["generation_s"] for c in calls[1:]) if len(calls) > 1 else None
    final = "pass" if calls[-1]["status"] == "pass" else "deadline"
    return dict(id=key, direct=dict(status=calls[0]["status"]), assisted=dict(status=final),
                round1_s=first+5, round1_model_s=first, round2_model_s=second,
                round2_s=None if second is None else second+4,
                requests={str(i): c for i, c in enumerate(calls, 1)})


class Throughput(unittest.TestCase):
    def setUp(self):
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.rows = [project("CP-041", call(1, 120)),
                     project("CP-042", call(3, 60, "wrong_answer", (30, 24)),
                             call(1, 20, "truncated"), call(9, 900))]

    def write(self, name="run", rows=None):
        rows = rows or self.rows
        counts = [c.get("completion_tokens") for r in rows for c in r["requests"].values()]
        stats = dict(label=name, model=name, card=dict(model_name=name), protocol="fixture",
                     ranked=False, smoke=False, sessions=1, elapsed_s=500, active_s=490, telemetry={},
                     framework_version="5.0.0", revisions=[None], seed_unreported=len(counts), seed_mismatch=0,
                     completion_tokens=None if None in counts else sum(counts))
        path = self.home / (name + ".csv")
        report.write_trials(path, rows, stats, {r["id"]: report.DOMAINS[r["id"][:2]] for r in rows})
        return path

    def test_weighted_by_request_time_and_draft_offers(self):
        path = self.write()
        with path.open(newline="") as stream:
            first, second = csv.DictReader(stream)
        self.assertEqual(list(second), report.MEASURED)
        self.assertEqual(first["round2_tok_s"], "")
        self.assertEqual(second["round2_completion_tokens"], "920")
        self.assertEqual(second["round2_tok_s"], "92.0")
        self.assertEqual(second["round2_drafts_offered"], "20")
        self.assertEqual(second["round2_drafts_accepted"], "8")
        self.assertNotIn("private-", path.read_text())
        result = report.read_trials(path)
        calls = throughput.requests(result["trials"])
        initial, retries = throughput.rounds(calls)
        self.assertEqual((initial.rate, initial.acceptance), (45, 70))
        self.assertEqual((retries.rate, retries.seconds, retries.count), (92, 10, 2))
        html = scorecard.render(dict(runs=[result], csv=True))
        for value in ("45.0 tok/s", "70.0%", "92.0 tok/s", "CP-042 · retry 2", "Generation throughput",
                      "Draft acceptance and speed", "2 of 2 measured", "Request details"):
            self.assertIn(value, html)
        self.assertNotIn("<script", html)
        self.assertNotIn("private-", html)

    def test_timeout_missing_usage_and_zero_are_distinct(self):
        rows = [project("CG-024", call(1, 0, "truncated", (0, 0)), call(2, 60, "wrong_answer"),
                        call(358, None, "generation_timeout", None))]
        path = self.write(rows=rows)
        with path.open(newline="") as stream:
            row = next(csv.DictReader(stream))
        self.assertEqual(row["round1_tok_s"], "0.0")
        self.assertEqual(row["round1_drafts_offered"], "0")
        for field in ("round2_tok_s", "round2_completion_tokens", "round2_drafts_offered"):
            self.assertEqual(row[field], "")
        result = report.read_trials(path)
        initial, retries = throughput.rounds(throughput.requests(result["trials"]))
        self.assertIsNone(initial.acceptance)
        self.assertIsNone(result["completion_tokens"])
        self.assertEqual(result["overall"]["round2_model_s"], 360)
        self.assertEqual((retries.rate, retries.measured, retries.count), (30, 1, 2))
        html = scorecard.render(dict(runs=[result]))
        for value in ("30.0*", "Partial · 1/2", "1 of 2 measured", "Generation timeout", "358.00"):
            self.assertIn(value, html)

    def test_zero_seconds_or_unreported_tokens_have_no_speed(self):
        path = self.write(rows=[project("PY-041", call(0, 100)), project("CV-042", call(10, None))])
        result = report.read_trials(path)
        html = scorecard.render(dict(runs=[result]))
        self.assertIn("0 of 2 measured", html)
        self.assertNotIn('id="vx-retry"', html)
        self.assertNotIn('class="vx-dot"', html)
        self.assertNotIn("nan%", html)

    def test_invalid_export_fields_fail_before_writing_html(self):
        source = self.write()
        with source.open(newline="") as stream:
            first, second = csv.DictReader(stream)
        for key, value in [("round2_tok_s", "inf"), ("round1_completion_tokens", "61"),
                           ("round2_drafts_offered", "21"), ("requests_json", "[]")]:
            with self.subTest(field=key), self.assertRaises(ValueError):
                report.parse_row(dict(second, **{key: value}))
        for field, value in [("status", "pass"), ("round", True), ("generation_s", -1),
                             ("completion_tokens", True), ("prompt_tokens", 0.1),
                             ("draft", {"offered": 2, "accepted": 3}), ("status", "<script>")]:
            calls = json.loads(second["requests_json"])
            calls[1][field] = value
            with self.subTest(field=field), self.assertRaises(ValueError):
                report.parse_row(dict(second, requests_json=json.dumps(calls)))
        first["run_json"] = json.dumps(dict(json.loads(first["run_json"]), completion_tokens=1))
        with source.open("w", newline="") as stream:
            writer = csv.DictWriter(stream, fieldnames=report.MEASURED)
            writer.writeheader()
            writer.writerows([first, second])
        dest = self.home / "invalid.html"
        with self.assertRaisesRegex(ValueError, "run token total"):
            report.export(source, dest)
        self.assertFalse(dest.exists())

    def test_multi_model_with_shuffled_projects_and_legacy_input(self):
        a = self.write("alpha")
        b = self.write("beta", [project("CP-042", call(5, 600)), project("CP-041", call(2, 100))])
        old = self.home / "legacy.csv"
        with a.open(newline="") as src, old.open("w", newline="") as out:
            writer = csv.DictWriter(out, fieldnames=report.PORTABLE, extrasaction="ignore")
            writer.writeheader()
            writer.writerows(csv.DictReader(src))
        mixed = scorecard.render(report.compare([a, old, b]))
        panel = mixed.split('<section id="speed">')[1].split("</section>")[0]
        self.assertEqual(mixed.count('class="vx-strip"'), 3)
        self.assertIn("Unavailable", panel)
        self.assertIn("No retries", panel)
        self.assertIn("0–150 tok/s", panel)
        values = panel.split('class="projectid">CP-042</span>')[1].split("</div>")[0]
        for rate in ("20.0", "92.0", "120.0"):
            self.assertIn(f"<b>{rate}</b>", values)
        self.assertNotIn("led Round 1", panel)
        legacy = scorecard.render(dict(runs=[report.read_trials(old)], csv=True))
        self.assertIn("Per-request throughput unavailable", legacy)

    def test_retries_ordered_numerically_and_flat_charts_are_valid(self):
        retries = [call(1, 40, "wrong_answer") for _ in range(10)]
        row = project("CV-041", *retries, call(1, 40))
        row["requests"] = dict(sorted(row["requests"].items()))
        run = report.read_trials(self.write(rows=[row]))
        html = scorecard.render(dict(runs=[run]))
        self.assertLess(html.index("retry 9</a>"), html.index("retry 10</a>"))
        self.assertNotIn("Pearson r =", html)
        self.assertNotIn("nan%", html)
        for values in ([0], [100], [3, 99], [60.2, 74.4]):
            ticks = speed_charts.ticks(values, percent=True)
            self.assertTrue(0 <= ticks[0] <= min(values) <= max(values) <= ticks[-1] <= 100)
            self.assertGreater(ticks[-1], ticks[0])
