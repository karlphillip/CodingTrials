"""Protect the boundary between test discovery and scored evaluator code."""

from pathlib import Path
import unittest
from unittest.mock import patch

from controller import collection, protocol
from controller.core import protocol as core
from engineering import evaluate
from tools import manifest, operations, releases


class SourceLayout(unittest.TestCase):
    def test_v21_controls_are_separate_from_the_shared_worker(self):
        self.assertEqual(evaluate.VERSION, "2.1.0")
        self.assertEqual(operations.CHECKS, protocol.ROOT / "checks/v2.1/worker.json")
        self.assertNotEqual(operations.V2_RELEASE, operations.RELEASE)
        self.assertEqual(operations.RELEASE,
                         "9b792b091c733d3e8906fa9243bde3a44727a927c7d373a363d8fb1c1a581316")
        self.assertEqual(protocol.source_id(),
                         "6c5aa5817ca15ab35cf895f5038e823056124d070d602213f4e947b5eea271f7")
        self.assertEqual(releases.two_round_id(protocol.source_id()),
                         "272e63e8265882eb8794a33b2f0affb275520fc064ee0f8b18a37c4426195e1c")
        self.assertEqual(collection.code_id("challenge-4"),
                         "f72e3d137652426c9673b7f9d8ef7f8111f9a137161d948316f20357267a7bef")
        self.assertEqual(protocol.code_id(),
                         "023ae2e11867621d52f9a477d7cfce0e98545d22347c9be436ecbeb92c00c2ac")
        self.assertEqual(collection.code_id("complete"),
                         "f962bfa25d6edf059e9c0d08829c82035ef0669bd9060746bd61bc94aa659d70")

    def test_domain_case_membership(self):
        from domains.cpp import boundaries as cpp
        from domains.graphics import boundaries as graphics
        from domains.python import boundaries as python
        from domains.vision import boundaries as vision

        for prefix, cases in (("cp", cpp), ("cg", graphics), ("py", python), ("cv", vision)):
            with self.subTest(prefix=prefix):
                self.assertEqual(set(cases.EXTRA), {f"{prefix}{i}" for i in range(31, 47)})

    def test_regression_tests_are_verified_but_do_not_define_the_benchmark(self):
        checksums = manifest.generate()
        controller = protocol.code_id()
        pack = collection.code_id("complete")
        here = Path(__file__).resolve()
        read = Path.read_bytes

        def changed(path):
            return read(path) + (b"\n" if path == here else b"")

        with patch.object(Path, "read_bytes", changed):
            self.assertNotEqual(manifest.generate(), checksums)
            self.assertEqual(protocol.code_id(), controller)
            self.assertEqual(collection.code_id("complete"), pack)

    def test_evaluator_changes_cannot_reuse_relocated_release(self):
        controller = protocol.code_id()
        pack = collection.code_id("complete")
        original = core.code_id()
        read = Path.read_bytes
        for relative in ("domains/graphics/boundaries.py", "controller/core/runner.py"):
            with self.subTest(relative=relative):
                def changed(path):
                    return read(path) + (b"\n" if path == protocol.ROOT / relative else b"")

                with patch.object(Path, "read_bytes", changed):
                    self.assertNotEqual(core.code_id(), original)
                    self.assertNotEqual(protocol.code_id(), controller)
                    self.assertNotEqual(collection.code_id("complete"), pack)
                    self.assertEqual(protocol.code_id(), protocol.source_id())
                    self.assertEqual(releases.two_round_id(protocol.source_id()), protocol.source_id())
                    self.assertEqual(releases.scoring_id(protocol.source_id()), protocol.source_id())
