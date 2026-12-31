"""Exercise the worker startup wrapper without executing any saved submissions."""

from contextlib import redirect_stdout, redirect_stderr
from io import BytesIO, TextIOWrapper
import signal
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from tools import tsan_launch as launcher

MAPPING = b"FATAL: ThreadSanitizer: unexpected memory mapping 0x7402f2c72000-0x7402f3100000\n"
COLLISION = (66, b"", launcher.INIT + MAPPING)
INIT_SEGV = (-signal.SIGSEGV, b"", launcher.INIT)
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
            self.launch(COLLISION, INIT_SEGV, COLLISION, (0, rows, launcher.READY)),
            (0, rows, b"TSan startup retries: 2 mapping, 1 SIGSEGV\n"),
        )

    def test_detector_after_collision_still_fails_with_real_report(self):
        self.assertEqual(
            self.launch(INIT_SEGV, (66, b"", launcher.READY + RACE)),
            (66, b"", b"TSan startup retries: 0 mapping, 1 SIGSEGV\n" + RACE),
        )

    def test_signal_needs_entry_without_return_and_no_other_output(self):
        for result in (
            (-signal.SIGSEGV, b"", b""),
            (-signal.SIGSEGV, b"", launcher.READY),
            (-signal.SIGSEGV, b"partial", launcher.INIT),
            (-signal.SIGSEGV, b"", launcher.INIT + RACE),
            (-signal.SIGSEGV, b"", launcher.INIT + b"\n"),
            (-signal.SIGABRT, b"", launcher.INIT),
        ):
            with self.subTest(result=result):
                code, out, err = self.launch(result)
                self.assertEqual(code, 128 - result[0])
                self.assertEqual(out, result[1])
                self.assertIn(b"stopped by signal", err)
                self.assertNotIn(b"retries", err)
        code, _, err = self.launch(*([COLLISION] * 10), (-signal.SIGSEGV, b"", launcher.READY))
        self.assertEqual(code, 139)
        self.assertIn(b"10 mapping, 0 SIGSEGV", err)
        self.assertIn(b"signal 11 after TSan initialization", err)

    def test_unrelated_failures_and_post_start_errors_are_final(self):
        for result in (
            (66, b"", MAPPING),
            (66, b"", launcher.INIT + RACE),
            (66, b"", launcher.INIT + MAPPING + RACE),
            (66, b"partial", launcher.INIT + MAPPING),
            (1, b"", launcher.INIT + MAPPING),
            (66, b"", launcher.INIT + b"FATAL: ThreadSanitizer: unexpected memory mapping\n"),
            (66, b"", launcher.INIT + b"FATAL: ThreadSanitizer: unsupported platform\n"),
            (0, b"", b""),
            (0, b"", launcher.INIT),
        ):
            with self.subTest(result=result):
                code, out, err = self.launch(result)
                self.assertNotEqual(code, 0)
                self.assertEqual(out, result[1])
                self.assertIn(result[2].removeprefix(launcher.INIT), err)
                self.assertIn(b"initialization was not confirmed", err)
        self.assertEqual(self.launch((66, b"", launcher.READY + MAPPING)), (66, b"", MAPPING))

    def test_exhaustion_remains_a_diagnostic_failure(self):
        with patch.object(launcher, "MAX_STARTS", 3):
            code, out, err = self.launch(COLLISION, INIT_SEGV, COLLISION)
            crash, _, message = self.launch(INIT_SEGV, INIT_SEGV, INIT_SEGV)
        self.assertEqual((code, out), (66, b""))
        self.assertIn(b"after 3 attempts", err)
        self.assertTrue(err.endswith(MAPPING))
        self.assertEqual(crash, 139)
        self.assertIn(b"after 3 attempts", message)
        self.assertIn(b"signal 11 inside __tsan_init", message)
