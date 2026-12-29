"""Device and viewer fixtures. No GPU, model, or live benchmark needed."""

import io
import os
from contextlib import redirect_stderr
from importlib.util import find_spec
from pathlib import Path
import subprocess
import unittest
from unittest.mock import patch

from controller import __main__ as cli
from controller import monitor, resources


class Samples(unittest.TestCase):
    def test_gpu_and_partial_telemetry(self):
        with patch.object(resources.shutil, "which", return_value="nvidia-smi"), \
             patch.object(resources.subprocess, "run") as call:
            self.assertIsNone(resources.gpu("off"))
            call.assert_not_called()
            call.return_value.stdout = "90, 20500, 24463, 63.5, [N/A]\n"
            self.assertEqual(resources.gpu("1"), dict(device="1", util=90, used=20500,
                                                      total=24463, temp=63.5, watts=None))
            call.return_value.stdout = "broken"
            self.assertIsNone(resources.gpu("auto"))
            call.side_effect = subprocess.TimeoutExpired("gpu", 3)
            self.assertIsNone(resources.gpu("auto"))

    def test_windows_host_and_fallback_label(self):
        with patch.dict(os.environ, {"WSL_DISTRO_NAME": "fixture"}), \
             patch.object(resources.shutil, "which", return_value="node.exe"), \
             patch.object(resources.subprocess, "run") as call:
            call.return_value.stdout = "[45, 50, 100]"
            self.assertEqual(resources.host(), ("Windows", 45, 50, 100))
            if find_spec("psutil"):
                call.return_value.stdout = "bad"
                self.assertEqual(resources.host()[0], "WSL guest")

    def test_aggregates_and_unknown_tokens(self):
        m = dict(label="Demo", model="fixture", protocol=dict(repeats=3, pack="complete", gpu_sampling="auto",
                 tasks=[dict(id="p", domain="Python"), dict(id="c", domain="C++")]))
        row = dict(id="p", direct=dict(solved=False), assisted=dict(solved=True),
                   requests={"direct": dict(generation_s=2, completion_tokens=12),
                             "repair": dict(generation_s=3, completion_tokens=18)})
        progress = monitor.progress(m, [row])
        self.assertEqual((progress["repairs"], progress["tokens_per_s"]), (1, 6))
        self.assertEqual(progress["domains"]["Python"], dict(saved=1, total=3, direct=0, assisted=1))
        del row["requests"]["direct"]["completion_tokens"]
        self.assertIsNone(monitor.progress(m, [row])["tokens_per_s"])

    def test_cli_guards(self):
        for option in ("--json", "--watch"):
            with self.assertRaises(SystemExit), redirect_stderr(io.StringIO()):
                cli.parse(["status", "Run", "--tui", option])


@unittest.skipUnless(find_spec("textual") and find_spec("psutil"), "install requirements-monitor.txt")
class Viewer(unittest.IsolatedAsyncioTestCase):
    async def test_read_only_refresh_and_exit(self):
        from controller.live import LiveDashboard
        from textual.widgets import ProgressBar
        state = dict(label="Demo", model="[fixture]", pack="complete", difficulty="expert", gpu="auto",
                     saved=1, total=3, session="001", next_unsaved=["py42", 2], state="running",
                     estimated_remaining_s=30, last_update_utc="now", verified=False,
                     domains={"Python": dict(total=3, saved=1, direct=0, assisted=1)},
                     requests=2, repairs=1, tokens_per_s=None)
        final = dict(state, state="verified", verified=True, next_unsaved=None, saved=3)
        snapshots = [FileNotFoundError(), state, final, final]
        with patch.object(monitor, "snapshot", side_effect=snapshots) as read, \
             patch.object(resources, "gpu", return_value=None), \
             patch.object(resources, "host", return_value=("Linux", 30, 2**30, 2**31)):
            app = LiveDashboard(Path("does-not-exist"))
            async with app.run_test(size=(80, 24)) as pilot:
                await app.workers.wait_for_complete()
                self.assertIn("unavailable", str(app.query_one("#warning").content))
                await pilot.press("r")
                await app.workers.wait_for_complete()
                self.assertEqual(app.query_one(ProgressBar).progress, 1)
                self.assertIn("py42", str(app.query_one("#checkpoint").content))
                self.assertIn("Python", str(app.query_one("#results").content))
                devices = str(app.query_one("#devices").content)
                for text in ("GPU unavailable", "CPU 30.0%", "RAM 1.0 / 2.0 GiB"):
                    self.assertIn(text, devices)
                app.tick()
                await app.workers.wait_for_complete()
                self.assertIn("VERIFIED", str(app.query_one("#state").content))
                app.tick()
                await app.workers.wait_for_complete()
                self.assertEqual(read.call_count, 3)
                await pilot.press("r")
                await app.workers.wait_for_complete()
                self.assertEqual(read.call_count, 4)
                await pilot.press("q")
