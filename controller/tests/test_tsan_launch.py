"""Exercise the worker startup wrapper without executing any saved submissions."""

from contextlib import redirect_stdout, redirect_stderr
from io import BytesIO, TextIOWrapper
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from tools import tsan_launch as launcher

MAPPING = b"FATAL: ThreadSanitizer: unexpected memory mapping 0x7402f2c72000-0x7402f3100000\n"
COLLISION = (66, b"", MAPPING)
RACE = b"WARNING: ThreadSanitizer: data race (pid=123)\n"


class SanitizerStartup(unittest.TestCase):
    def launch(self, *runs):
        inputs = b"2 1 4\n2 5 6\n"
        stream = iter(runs)

        def execute(cmd, *, input, stdout, stderr):
            self.assertEqual(len(cmd), 1)
            self.assertEqual(cmd[0].name, "instrumented")
            self.assertEqual(input, inputs)
            code, out, err = next(stream)
            stdout.write(out)
            stderr.write(err)
            return SimpleNamespace(returncode=code)

        out, err = BytesIO(), BytesIO()
        with (
            patch.object(launcher.subprocess, "run", side_effect=execute) as run,
            patch.object(launcher.sys, "stdin", SimpleNamespace(buffer=BytesIO(inputs))),
            redirect_stdout(TextIOWrapper(out, write_through=True)) as output,
            redirect_stderr(TextIOWrapper(err, write_through=True)) as errors,
        ):
            code = launcher.main()
            self.assertEqual(run.call_count, len(runs))
            return code, output.buffer.getvalue(), errors.buffer.getvalue()

    def test_retry_before_start_only_and_preserve_input_and_output(self):
        rows = b"1 5\n1 11\n"
        self.assertEqual(self.launch((0, rows, launcher.READY)), (0, rows, b""))
        self.assertEqual(
            self.launch(COLLISION, COLLISION, (0, rows, launcher.READY)),
            (0, rows, b"TSan layout retries: 2\n"),
        )

    def test_detector_after_collision_still_fails_with_real_report(self):
        self.assertEqual(
            self.launch(COLLISION, (66, b"", launcher.READY + RACE)),
            (66, b"", b"TSan layout retries: 1\n" + RACE),
        )

    def test_unrelated_failures_and_post_start_errors_are_final(self):
        for result in (
            (66, b"", RACE),
            (66, b"", MAPPING + RACE),
            (66, b"partial", MAPPING),
            (1, b"", MAPPING),
            (66, b"", b"FATAL: ThreadSanitizer: unexpected memory mapping\n"),
            (66, b"", b"FATAL: ThreadSanitizer: unsupported platform\n"),
        ):
            with self.subTest(result=result):
                self.assertEqual(self.launch(result), result)
        self.assertEqual(self.launch((66, b"", launcher.READY + MAPPING)), COLLISION)
        self.assertEqual(self.launch((-11, b"", b""))[0], 139)
        self.assertNotEqual(self.launch((0, b"", b""))[0], 0)

    def test_exhaustion_remains_a_diagnostic_failure(self):
        with patch.object(launcher, "MAX_STARTS", 3):
            code, out, err = self.launch(COLLISION, COLLISION, COLLISION)
        self.assertEqual((code, out), (66, b""))
        self.assertIn(b"after 3 address layout conflicts", err)
        self.assertTrue(err.endswith(MAPPING))
