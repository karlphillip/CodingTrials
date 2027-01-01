"""Challenge tests use loopback-free fixtures. Real controls run separately in CI."""

from contextlib import redirect_stderr, redirect_stdout
import io
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import zipfile

from bench.tasks import fingerprint
from controller import __main__ as cli
from controller import calibration, challenge, dashboard, protocol, report, runner, scope
from controller.challenge import controls
from domains.graphics import camera, lighting, mesh
from engineering import evaluate, transport
from controller.tests.test_lab import answer, mock_reply, mock_worker
from controller.tests.test_core import IMAGE
from tools import operations
from controller.core import protocol as pack


def record(t):
    return {name: {m: list(bad) for m in t.modes}
            for name, bad in [("reference", []), ("starter", [1, 5, 23]),
                              *((key, [] if key == "alternate" else [23+i]) for i,key in enumerate(t.controls))]}


class Catalog(unittest.TestCase):
    def test_isolated_profiles(self):
        full = scope.inventory("all", "challenge")
        self.assertEqual(full["trials"], 24)
        self.assertEqual(scope.inventory("cpp", "challenge", confirmation=True)["trials"], 20)
        self.assertEqual(scope.inventory("graphics", "challenge", True)["trials"], 1)
        self.assertEqual(scope.inventory("all", "challenge", True)["trials"], 2)
        self.assertEqual(scope.inventory("all", "preview")["trials"], 192)
        self.assertEqual({t["id"] for t in full["tasks"]},
                         {f"{p}-{k:03}" for p in ("CP", "CG") for k in range(8, 33, 8)})
        self.assertEqual({t["difficulty"] for t in full["tasks"]}, {"Challenge"})
        for d in ("vision", "python"):
            with self.assertRaisesRegex(ValueError, "unavailable"):
                scope.projects(d, profile="challenge")
        with redirect_stderr(io.StringIO()):
            for args in (["--confirmation"], ["--profile", "standard"],
                         ["--profile", "challenge", "--smoke", "--confirmation"]):
                with self.assertRaises(SystemExit):
                    cli.parse(["run", "Bad", *args])

    def test_contracts_and_blind_inputs(self):
        for task in challenge.suite():
            self.assertEqual(len(task.cases), 28)
            self.assertEqual(len(task.expected), 28)
            self.assertEqual(task.modes, ["release", "checked"])
            self.assertEqual(task.parse(answer(task)), task.correct)
            self.assertNotIn(next(iter(task.correct.values())), task.prompt())
            for stage in (range(4), range(4, 28)):
                job = task.packet(task.correct, stage, "release")
                self.assertEqual(len(job["stdin"].splitlines()), len(stage))
                self.assertEqual(set(job), {"files", "stdin", "mode", "lang"})
                if task.id == "CP-024":
                    self.assertIn("set(HIDDEN " + str(int(stage.start == 4)) + ")",
                                  job["files"]["client/CMakeLists.txt"])
                    self.assertNotIn("checks.hpp", task.prompt())

    def test_independent_anchors(self):
        base = next(camera.cases())
        shifted = base.copy()
        for i in [0, 1, 2, 13, 14, 15]:
            shifted[i] += 2**45
        self.assertEqual(camera.oracle(base), camera.oracle(shifted))
        self.assertEqual(camera.oracle(base)[2], 70.75)
        views = list(map(camera.oracle, camera.cases()))
        self.assertEqual(views[18:], views[1:11])
        # One visible delta event, unit probability and cosine, inverse square.
        import math
        delta = [1, 1, 1, 1, 1, 1, 1, 1, 1, 2, 0, 10, 1, 4, 8, 12,
                 0, 1, 1, 1, 2, 0, 10, 1, 4, 8, 12]
        self.assertEqual(lighting.oracle(delta), [1/math.pi, 2/math.pi, 3/math.pi])
        self.assertEqual(mesh.oracle(next(mesh.cases()))[:2], [1, 7])

    def test_controls_require_both_builds_and_a_withheld_failure(self):
        t = challenge.suite(True)[0]
        controls.validate(t, record(t))
        for name, bad in (("reference", [1]), ("alternate", [5]), ("starter", [5]),
                          ("emplace", [1]), ("emplace", [29])):
            data = record(t)
            data[name] = {m: bad for m in t.modes}
            with self.assertRaises(ValueError):
                controls.validate(t, data)
        data = record(t)
        data["starter"]["checked"] = [1, 7, 23]
        with self.assertRaises(ValueError):
            controls.validate(t, data)
        with self.assertRaises(ValueError):
            controls.path_for(controls.code_id(), evaluate.NATIVE)


class Workflow(unittest.TestCase):
    def setUp(self):
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.dict(os.environ, {}, clear=True))
        self.enterContext(patch.object(controls, "RECEIPTS", self.home / "receipts"))
        self.enterContext(patch.object(protocol, "RUNS", self.home / "runs"))
        self.enterContext(patch.object(operations, "linux_engine"))
        self.enterContext(patch.object(evaluate, "image_id", return_value=IMAGE))
        self.enterContext(patch.object(operations, "discover", side_effect=AssertionError("network")))
        self.enterContext(patch.object(transport, "request", side_effect=AssertionError("network")))
        self.out = self.enterContext(redirect_stdout(io.StringIO()))
        self.items = challenge.suite()
        code = controls.code_id()
        self.path = controls.path_for(code, IMAGE)
        self.path.parent.mkdir()
        data = dict(pack=challenge.PACK, code=code, image=IMAGE,
                    tasks=[pack.descriptor(t) for t in self.items],
                    controls={t.id: record(t) for t in self.items})
        self.path.write_text(json.dumps(dict(data, digest=fingerprint(data))))

    def args(self, label, *extra):
        return cli.parse(["run", label, "--profile", "challenge", "--model", label,
                          "--context", "131072", "--gpu", "off", "--transport", "direct",
                          "--base-url", "http://127.0.0.1:8080/v1", *extra])

    def check_doctor(self, expected):
        with redirect_stdout(io.StringIO()) as output:
            status = controls.doctor(True)
        state = json.loads(output.getvalue())
        self.assertEqual(status, expected, state)
        return state

    @patch.dict(os.environ, {"LEB_TRANSPORT": "direct"})
    def test_preflight_separate_receipt(self):
        # Match self.args(). The fixture clears PATH, but a WSL kernel still
        # selects Windows in auto mode even without WSL_DISTRO_NAME.
        with patch.object(pack, "verify", side_effect=AssertionError("v3 receipt")):
            controls.setup(2)
            self.assertEqual(self.check_doctor(0)["verified_controls"], 8)
            m, folder, _ = protocol.plan(self.args("A"))
        self.assertEqual(m["protocol"]["track"], "challenge")
        self.assertEqual(folder.parent, protocol.RUNS / "challenge")
        self.assertFalse(folder.parent.exists())
        with self.assertRaisesRegex(ValueError, "Missing matching"):
            controls.verify("sha256:" + "1"*64)
        self.path.write_text("{}")
        self.assertFalse(self.check_doctor(1)["ready"])
        with self.assertRaises(KeyError):
            protocol.plan(self.args("B"))

    def test_doctor_auto_detects_wsl_and_checks_windows_node(self):
        with patch.object(operations.platform, "release", return_value="6.6-microsoft-standard-WSL2"), \
             patch.object(operations.shutil, "which", return_value=None) as which:
            missing = self.check_doctor(1)
            which.assert_called_once_with("node.exe")
            self.assertEqual(missing["transport"], "windows")
            self.assertEqual(missing["verified_controls"], 8)
            self.assertFalse(missing["ready"])
            self.assertIn("node.exe", missing["issues"][0])

            which.return_value = "/mnt/c/Program Files/nodejs/node.exe"
            ready = self.check_doctor(0)
            self.assertEqual(ready["transport"], "windows")
            self.assertTrue(ready["ready"])
            self.assertEqual(ready["issues"], [])

    def test_order_and_confirmation(self):
        for flags, n in [([], 24), (["--smoke"], 2), (["--confirmation"], 40)]:
            full = protocol.plan(self.args("A", *flags))[0]["protocol"]
            self.assertEqual(len(full["schedule"]), n)
            sub = protocol.plan(self.args("A", "--domain", "C++", *flags))[0]["protocol"]
            self.assertEqual(sub["schedule"], [r for r in full["schedule"] if r[0].startswith("CP")])
        m, _, _ = protocol.plan(self.args("B"))
        for key, value in [("domain", "cpp"), ("track", "projects"), ("pack", "v3-projects"),
                           ("repeats", 5), ("schedule", [])]:
            bad = dict(m["protocol"], **{key: value})
            with self.assertRaises(ValueError):
                protocol.validate(dict(m, protocol=bad, protocol_id=fingerprint(bad)))

    def fixture(self, label, *flags, fail=False):
        m, folder, archive = protocol.plan(self.args(label, *flags))
        items = protocol.validate(m)
        worker = mock_worker(items)
        lookup = {t.prompt(): t for t in items}
        def reply(m, messages):
            t = lookup[messages[0]["content"]]
            return dict(mock_reply(answer(t, not fail or len(messages) == 3)), served_model=label)
        with patch.object(transport, "sample", side_effect=reply), \
             patch.object(evaluate, "docker", side_effect=lambda packet, image: worker(packet)):
            stats = runner.execute(m, folder)
        self.assertEqual(stats["assisted"]["score"], 100)
        self.assertEqual(stats["direct"]["score"], 0 if fail else 100)
        report.archive(folder, archive)
        with zipfile.ZipFile(archive) as z:
            self.assertIsNone(z.testzip())
        return folder

    def test_complete_comparison_and_calibration(self):
        a = self.fixture("A")
        b = self.fixture("B", "--match", str(a), fail=True)
        self.assertEqual(report.compare(a, b)["direct"]["delta_B_minus_A_pp"], -100)
        data = dashboard.verified_data([a, b])
        self.assertEqual(data["domains"], ["C++", "Graphics"])
        self.assertEqual(data["pack"], "challenge-1")
        self.assertEqual(data["calibration"], calibration.summarize(data))
        self.assertEqual(data["runs"][1]["repetition"]["repair"]["identical"], 8)
        self.assertEqual(data["runs"][1]["repairs"]["same_reply_attempted"]["identical"], 0)
        self.assertIn("C++ and Graphics", (a / "report.md").read_text())
        self.assertEqual(data["runs"][1]["repairs"]["fixes"], 24)
        out = self.home / "audit.json"
        calibration.export([a, b], out)
        self.assertEqual(json.loads(out.read_text())["totals"], {"assisted_perfect": 8})
        with self.assertRaises(FileExistsError):
            calibration.export([a, b], out)
        with self.assertRaises(ValueError):
            calibration.export([a, a], None)
        with self.assertRaisesRegex(ValueError, "Different protocols"):
            protocol.plan(self.args("C", "--confirmation", "--match", str(a)))

    def test_confirmation_does_not_promote_screening_results(self):
        flags = ("--confirmation", "--domain", "graphics")
        folders = [self.fixture(label, *flags) for label in "XYZ"]
        pair = calibration.summarize(dashboard.verified_data(folders[:2]))
        self.assertEqual(pair["totals"]["screen_only"], 4)
        data = dashboard.verified_data(folders)
        self.assertEqual(calibration.summarize(data)["totals"]["review_for_saturation"], 4)
        for run in data["runs"]:
            for trial in run["trials"]:
                if trial["id"] == "CG-008":
                    trial["direct"]["status"] = "truncated"
                    trial["assisted"]["status"] = "wrong_answer"
        totals = calibration.summarize(data)["totals"]
        self.assertEqual((totals["direct_budget"], totals["audit_task"]), (1, 1))
        data["runs"][1]["model"] = "X"
        with self.assertRaisesRegex(ValueError, "distinct served"):
            calibration.summarize(data)
        with self.assertRaisesRegex(ValueError, "unranked"):
            calibration.summarize(dict(data, smoke=True))
