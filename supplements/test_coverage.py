"""Host tests for the supplemental runner. No compilation or model connections."""
import copy
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
import coverage_check as cc
from scenarios import build, mutant


class Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tasks = cc.tasks.suite("projects", cc.SEED)
        cls.jobs = {t.id: build(t) for t in cls.tasks}

    def test_project_set(self):
        self.assertEqual(len(self.jobs), 16)
        self.assertEqual(set(self.jobs), set(cc.FAILURES))
        for t, names in self.jobs.values():
            self.assertEqual(len(names), 8)
            self.assertEqual(len(set(map(cc.fingerprint, t.cases))), 8)
            self.assertEqual(t.dev, 0)
            self.assertEqual(len(t.expected), 8)
            self.assertEqual([k for k in t.correct if mutant(t)[k] != t.correct[k]],
                             ["engine.py" if t.lang == "py" else "src/engine.cpp"])

    def test_fresh_pairs(self):
        for old in self.tasks:
            new, _ = self.jobs[old.id]
            self.assertFalse(set(map(cc.fingerprint, old.cases)) & set(map(cc.fingerprint, new.cases)))
            self.assertEqual(cc.fingerprint(new.cases), cc.fingerprint(build(old)[0].cases))

    def test_vision_order_is_observable(self):
        t, _ = self.jobs["cv11"]
        for i, row in enumerate(t.expected):
            boxes = [row[x:x+5] for x in range(0, len(row), 5)]
            self.assertEqual(len(boxes), [2, 2, 2, 2, 3, 3, 1, 1][i])
            self.assertEqual(boxes != sorted(boxes, key=lambda a: (a[1], a[0])), i < 6)

    def test_depth_correct_packed_ids(self):
        t, _ = self.jobs["cv14"]
        for i, row in enumerate(t.expected):
            dst, src = [(6, 7), (3, 5), (5, 7), (3, 5)][i // 2]
            expected = [-1] * 10
            expected[dst] = src
            self.assertEqual(row, expected)

    def test_wrong_build_in_one_mode_never_counts_as_detected(self):
        t, names = self.jobs["cv14"]
        spec = dict(names=names, modes=t.modes)
        def output(packet):
            checked = packet["mode"] == "checked"
            return {"status": "run_error" if checked else "ok",
                    "stdout": "".join("0\n" for _ in names)}
        g = cc.grade((t, names), mutant(t), None, output)
        good = dict(status="pass", passed=8, failed=[],
                    builds={m: dict(status="pass", failed=[]) for m in t.modes})
        with self.assertRaises(ValueError):
            cc.validate_controls(t.id, spec, dict(reference=good, mutant=g))

    def test_timeout_not_misclassified(self):
        job = self.jobs["cg14"]
        g = cc.grade(job, None, "generation_timeout", lambda _: self.fail("unexpected worker"))
        self.assertEqual((g["status"], g["passed"], g["builds"]), ("generation_timeout", 0, {}))

    def test_wrong_worker_stops_before_execution(self):
        with patch.object(cc.evaluate, "image_id", return_value="other"), patch.object(cc.evaluate, "docker") as worker:
            with self.assertRaises(ValueError):
                cc.replay(None, ({"image": "expected"}, {}, {}))
            worker.assert_not_called()

    def test_one_bad_mutant_stops_controls(self):
        t, names = self.jobs["py11"]
        spec = {"scenarios": {t.id: dict(names=names, modes=t.modes)}}
        def answer(_):
            return {"status": "ok", "stdout": "".join(
                " ".join(map(str, [len(row), *row])) + "\n" for row in t.expected)}
        with self.assertRaisesRegex(ValueError, "mutant"):
            cc.control_phase(spec, {t.id: (t, names)}, answer)

    def test_comparison_only_uses_common_passes(self):
        def row(solved, passed):
            return {s: dict(original_solved=solved, extra=dict(status="pass" if passed else "wrong_answer"))
                    for s in cc.STAGES}
        a = dict(pack_id="pack", image="image", protocol="p", release_code="v", suite_digest="s",
                 model="A", completion="one", tasks={k: row(False, True) for k in cc.PAIRS})
        a["tasks"]["cp11"] = row(True, True)
        a["tasks"]["cv11"] = row(True, False)
        b = copy.deepcopy(a)
        b.update(completion="two", model="B")
        b["tasks"]["cv11"] = row(True, True)
        b["tasks"]["py12"] = row(True, False)
        c = cc.compare(a, b)
        self.assertEqual(c["direct"]["common_original_passes"], ["cp11", "cv11"])
        self.assertEqual(c["assisted"]["B_only_retained"], ["cv11"])
        self.assertEqual(c["assisted"]["both_retained"], ["cp11"])
        with self.assertRaises(ValueError):
            cc.compare(a, a)
        for key in ("pack_id", "image", "protocol", "release_code", "suite_digest"):
            with self.assertRaises(ValueError):
                cc.compare(a, dict(b, **{key: "mismatch"}))

    def test_changed_json_is_rejected(self):
        with tempfile.TemporaryDirectory() as d:
            f = Path(d) / "receipt.json"
            f.write_text(json.dumps({"digest": "wrong", "state": "finished"}))
            with self.assertRaises(ValueError):
                cc.checked_report(f)


if __name__ == "__main__":
    unittest.main()
