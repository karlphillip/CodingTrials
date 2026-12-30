"""The supported Docker builds pin both workers without editing frozen sources."""

import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from tools import build_worker as worker


class WorkerBuild(unittest.TestCase):
    def test_only_the_base_changes_for_both_workers(self):
        for pilot, folder, tag in ((False, "labworker", "local-engineering-bench:2"),
                                   (True, "worker", "local-engineering-bench:1")):
            context = worker.ROOT / folder
            original = (context / "Dockerfile").read_bytes()
            with self.subTest(folder=folder), patch.object(worker.subprocess, "run") as docker, \
                    patch.object(Path, "rglob", return_value=iter(())):
                worker.build(pilot=pilot)
                docker.assert_called_once()
                self.assertEqual(docker.call_args.args[0],
                                 ["docker", "build", "--file", "-", "--tag", tag, str(context)])
                self.assertTrue(docker.call_args.kwargs["check"])
                sent = docker.call_args.kwargs["input"]
                base, body = sent.split(b"\n", 1)
                self.assertRegex(base, rb"^FROM debian:bookworm-slim@sha256:[0-9a-f]{64}$")
                self.assertEqual(body, original.split(b"\n", 1)[1])
                self.assertEqual(original, (context / "Dockerfile").read_bytes())

    def test_fails_closed_on_unpinned_or_unexpected_recipes(self):
        recipe = b"FROM debian:bookworm-slim\nUSER 65534\n"
        base = worker.BASE.read_bytes()
        for bad in (b"FROM debian:bookworm-slim", base + b"RUN true\n",
                    base.replace(b"debian:", b"other:"), base.rstrip()[:-1]):
            with self.assertRaises(ValueError):
                worker.pinned_recipe(recipe, bad)
        for bad in (b"FROM other\nUSER 1", recipe + b"  From other\n"):
            with self.assertRaises(ValueError):
                worker.pinned_recipe(bad, base)

    def test_existing_images_and_missing_receipt_images_are_preserved(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(worker, "ROOT", Path(tmp)), \
                patch.object(worker.subprocess, "check_output", return_value=b"abc\n") as images, \
                patch.object(worker.subprocess, "run") as docker, patch.object(sys, "argv", ["build_worker"]):
            worker.main()
            images.return_value = b""
            checks = Path(tmp) / "checks/v3"
            checks.mkdir(parents=True)
            (checks / "receipt.json").write_text("{}")
            with self.assertRaisesRegex(ValueError, "original worker image"):
                worker.main()
            docker.assert_not_called()
