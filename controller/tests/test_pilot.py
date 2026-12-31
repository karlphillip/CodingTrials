"""Public inventory, probe discrimination and pilot contracts without model execution."""
from collections import Counter
from contextlib import redirect_stderr
from io import StringIO
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from bench.tasks import fingerprint
from controller import __main__ as cli
from controller import audit, catalog, frontier, pilot, scope
from controller.challenge import controls
from controller.core.protocol import descriptor
from controller.rounds import protocol
from controller.tests.test_core import IMAGE
from controller.tests.test_lab import answer
from engineering import evaluate


class Pilot(unittest.TestCase):
    def test_inventory(self):
        items = scope.projects("all", profile=pilot.PACK)
        self.assertEqual(items, pilot.suite())
        ids = {t.id for t in items}
        self.assertEqual(ids, {f"{code}-05{i}" for code in ("PY", "CP", "CG", "CV") for i in (1, 2)})
        self.assertFalse(ids.intersection(scope.metadata(frontier.PACK)))
        self.assertEqual(len(scope.metadata(frontier.PACK)) + len(ids), 100)
        self.assertEqual(scope.inventory("all", pilot.PACK)["trials"], 8)
        self.assertEqual(Counter(t.difficulty for t in items), {"Expert": 4, "Challenge": 4})
        for level in ("expert", "challenge"):
            subset = scope.projects("all", True, pilot.PACK, level)
            self.assertEqual([t for t in items if t.difficulty.lower() == level], subset)
        self.assertEqual(scope.projects("vision", True, pilot.PACK)[0].id, "CV-051")
        with redirect_stderr(StringIO()), self.assertRaises(SystemExit):
            cli.parse(["run", "old", "--profile", pilot.PACK])

    def test_preserved_descriptors(self):
        # Ordered descriptor hashes from the last pre-pilot main revision.
        for pack, expected in {
            "preview": "1dc57f5def038af50fde26d9fada56d4c13b867551473b6ce3abe78c46b72a12",
            "challenge": "8d0b84859d94ee542c4d1e29bf050b26c0e62c9cfe72e7316526b6a5c2b5db16",
            "challenge-2": "40472efa621e8d5488f5ad66f5e9dc1d84a2258ec98f1591a4c751b3cc27aba3",
            "challenge-3": "240715a845ec75553b11e0524fbb35019cc7c61a6c708f84930d93b2c1c0ef70",
            "complete": "4084ed87b0d2f42c621721fbcf0ce684521b20e8c5be28d0978866b0f3e8ddc3",
            "challenge-4": "cbb206f1c6d734bec201e7fc52d517b5f5fc1507da84715ebcc74d467b7a353f",
        }.items():
            items = scope.projects("all", profile=pack)
            self.assertEqual(fingerprint([descriptor(t) for t in items]), expected, pack)

    def test_partition_and_submission_contracts(self):
        for t in pilot.suite():
            with self.subTest(id=t.id):
                self.assertEqual((len(t.cases), t.dev, len(t.expected)), (28, 4, 28))
                self.assertEqual(len(set(map(fingerprint, t.cases))), 28)
                self.assertEqual(t.parse(answer(t)), t.correct)
                self.assertNotIn(answer(t), t.prompt())
                self.assertEqual(len(t.controls), 4)
                self.assertIn("alternate", t.controls)
                if t.domain == "Vision":
                    self.assertIn("OpenCV (cv2)", t.prompt())
                    self.assertNotIn("standard library only", t.prompt())
                if t.id == "CP-052":
                    for mode in t.modes:
                        public = t.packet(t.correct, range(4), mode)
                        hidden = t.packet(t.correct, range(4, 28), mode)
                        self.assertNotIn("Transport final", t.prompt())
                        self.assertIn("Transport final", hidden["files"]["devices.hpp"])
                        self.assertNotEqual(public["files"], hidden["files"])

    def test_protocol_and_registry(self):
        args = ("all", False, 131072, False, IMAGE, "3.12.3")
        p = protocol.settings(*args, pilot.PACK)
        self.assertFalse(p["ranked"])
        self.assertEqual(p["code"], "ba02032dea0d41ef7a333db3f5a316be0f6e6a6974f23ae7aa8efdd5c56ca3c0")
        self.assertEqual(p["pack_code"], "8cbabb6add00adcaffb85c51e205d9a969d299c0fb56509c1801910e36da041a")
        self.assertNotEqual(p["pack_code"], controls.code_id(frontier.PACK))
        self.assertTrue(all(t["contract"]["version"] == 1 for t in p["tasks"]))
        ranked = protocol.settings(*args)
        self.assertEqual(p["round1"], ranked["round1"])
        self.assertEqual(p["round2"], ranked["round2"])
        with self.assertRaises(ValueError):
            protocol.match(dict(protocol=p, protocol_id=fingerprint(p)), dict(protocol_id=fingerprint(ranked)))
        row = scope.metadata(pilot.PACK)["PY-051"]
        for field in ("version", "runtime", "data_format", "grader", "skills"):
            bad = dict(row, contract={**row["contract"], field: "custom"})
            with self.assertRaises(ValueError):
                catalog.check_contract(bad, "python")


class Audit(unittest.TestCase):
    def test_supplemental_cases(self):
        with patch.object(evaluate, "docker") as worker:
            data = audit.run()
            self.assertEqual((data["projects"], data["cases"], data["ranked"]), (16, 32, False))
            self.assertEqual(data["cases_digest"], "82729a0b2ac6c6e025f3138a33180cd951c966d311d0a7900734487bd42bf569")
            self.assertEqual(Counter(t.domain for t in audit.probes().values()),
                             {"Python": 4, "Vision": 4, "C++": 4, "Graphics": 4})
            with self.assertRaises(ValueError):
                audit.run(replay=True)
            worker.assert_not_called()

    def test_reject_surviving_fault_or_corrupt_target(self):
        t = audit.probes()["PY-041"]
        expected = "\n".join(" ".join(map(str, [len(row), *row])) for row in t.expected)
        with self.assertRaisesRegex(ValueError, "supplemental controls"):
            audit.check_controls(t, lambda job: dict(status="ok", stdout=expected))
        good, bad, a, b = audit.PAIRS[t.id]
        with patch.dict(audit.PAIRS, {t.id: (good, bad, (a[0], b[1]), b)}), self.assertRaises(ValueError):
            audit.probes()

    def test_output_is_exclusive_and_external(self):
        with tempfile.TemporaryDirectory() as home:
            out = Path(home)/"out.json"
            args = cli.parse(["audit", home, "--out", str(out)])
            with self.assertRaises(ValueError):
                audit.command(args)
            self.assertFalse(out.exists())
            out.write_text("unchanged")
            with self.assertRaises(ValueError):
                audit.command(cli.parse(["audit", "--out", str(out)]))
            self.assertEqual(out.read_text(), "unchanged")
