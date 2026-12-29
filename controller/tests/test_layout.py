"""Protect the boundary between test discovery and scored evaluator code."""

from pathlib import Path
import unittest
from unittest.mock import patch

from controller import collection, protocol
from controller.core import protocol as core
from tools import manifest


class SourceLayout(unittest.TestCase):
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
