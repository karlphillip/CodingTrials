"""Version 2 integration tests. No production transport can run arbitrary source on the host."""

import json
import shutil
import subprocess
import tempfile
import threading
import unittest
import zipfile
from argparse import Namespace
from contextlib import redirect_stdout
from http.server import BaseHTTPRequestHandler, HTTPServer
from io import StringIO
from pathlib import Path
from unittest.mock import patch

from bench.grader import InfrastructureError
from bench.tasks import DOMAINS, fingerprint
from engineering import cli, evaluate, reporting, run, tasks, transport
from labworker import launch

SEED = 20261221
P = {t.id: t for t in tasks.suite("projects", SEED)}
F = {t.id: t for t in tasks.suite("functions", SEED)}


def submission(files):
    return "".join("@@ " + key + "\n" + body for key, body in sorted(files.items()))


def answer(t, ok=True):
    return submission(t.correct if ok else {p: t.base[p] for p in t.editable})


def mock_reply(src, fail=None):
    return dict(
        content=src,
        failure=fail,
        served_model="fixture",
        generation_s=0.0,
        completion_tokens=32,
        prompt_tokens=64,
    )


def manifest(items, **settings):
    args = dict(
        track="projects",
        seed=SEED,
        direct_only=False,
        max_tokens=8192,
        smoke=False,
        temperature=0.0,
        timeout=300,
        repeats=1,
        context=0,
        windows=False,
        model="fixture",
        label=None,
        runtime="test",
        hardware="test",
        quant="test",
        base_url="http://127.0.0.1:8080/v1",
    )
    args.update(settings)
    return run.manifest_for(
        Namespace(**args),
        [dict(evaluate.task_info(t), baseline_failed=[1, 2, 5]) for t in items],
        "fixture",
    )


def mock_worker(items, hidden_miss=False):
    # Simulate the transport. No returned bytes are interpreted as executable source.
    allowed = {}
    for t in items:
        for correct, files in [(True, t.correct), (False, t.parse(answer(t, False)))]:
            for mode in t.modes:
                for indices in (range(t.dev), range(t.dev, len(t.cases))):
                    outputs = []
                    for i in indices:
                        want = t.expected[i]
                        bad = (not correct and i in (1, 2, 5)) or (hidden_miss and i == 5)
                        outputs.append(
                            "1 -88888888" if bad else " ".join(map(str, [len(want), *want]))
                        )
                    key = fingerprint(t.packet(files, indices, mode))
                    allowed[key] = dict(status="ok", stdout="\n".join(outputs) + "\n")
    return lambda job: allowed[fingerprint(job)]


class Contracts(unittest.TestCase):
    def test_partition_balance(self):
        for suite, n, cases in [(P, 16, 384), (F, 24, 878)]:
            self.assertEqual(len(suite), n)
            self.assertEqual(sum(len(t.cases) for t in suite.values()), cases)
            for d in DOMAINS:
                self.assertEqual(sum(t.domain == d for t in suite.values()), n // 4)
            self.assertEqual(sum(t.lang == "cpp" for t in suite.values()), n // 2)
            for t in suite.values():
                self.assertEqual(t.parse(answer(t)), t.correct)
                self.assertNotEqual(t.correct, {p: t.base[p] for p in t.editable})
                self.assertEqual(len(t.cases), len(t.expected))
                self.assertNotIn(submission(t.correct), t.prompt())
                self.assertEqual(len(t.cases) - t.dev, 20 if suite is P else 32)

    def test_seeds(self):
        for kind, g in [("projects", P), ("functions", F)]:
            for t in tasks.suite(kind, 909):
                self.assertEqual(t.prompt(), g[t.id].prompt())
                self.assertNotEqual(t.cases[t.dev :], g[t.id].cases[g[t.id].dev :])

    def test_paths_and_markers(self):
        t = P["cp11"]
        self.assertIsNone(t.parse("@@ ../unknown.cpp\nfile"))
        self.assertIsNone(t.parse(answer(t) + answer(t)))
        self.assertIsNone(t.parse("file"))
        self.assertIsNone(t.parse("@@ src/engine.cpp\ntext"))
        self.assertIsNone(t.parse("x" * 131073))
        with self.assertRaises(ValueError):
            t.packet({"../header": "a"}, [1], "release")
        with self.assertRaises(ValueError):
            launch.run(dict(mode="release", files={"../s": "1"}, lang="py", stdin=""))

    def test_contract_anchors(self):
        # Hand-calculated public failures, independent of the reference implementations.
        expected = dict(
            py11=[-1, -1, -1, 4, 3, -1, 1, 7, -1],
            py12=[1, 2, 4, -1, 0, -1],
            py13=[-1, 104, -3, 1, 0, 0],
            py14=[0, 10, 10, 24, 1],
            cp11=[7, 17],
            cp12=[0, 2, 2, -1, -1],
            cp13=[0, 8, 0, 0],
            cp14=[0, -99999, 2, 3, -99999],
            cv11=[1, 1, 2, 2, 1],
            cv12=[1, 0.625, 0, 4.375, 3.2],
            cv13=[1, 0],
            cv14=[-1, 0, -1],
            cg11=[2, 4, 2, 4, 7, 12, 1, 3, -4, 3, 6, 6],
            cg12=[92.5, -15, 4],
        )
        for k, want in expected.items():
            self.assertEqual(P[k].expected[1], want, k)
        self.assertAlmostEqual(P["cg13"].expected[1][0], 1 / 5.25)
        self.assertEqual(len(P["cg14"].expected[1]), 20)
        self.assertEqual(P["cg14"].expected[1][:5], [-1, 0.25, 0.5, 0.5, 1.25])
        self.assertEqual(len(F["cg02"].expected[4]), 16)

    def test_numeric(self):
        match = evaluate.match
        self.assertFalse(match(F["py06"], "1 360.0", [359.999999999]))
        for line in ["1 1.00000000000000001", "1 -inf", "1 nan", "2 1", "1 1_0", "1 1e9999"]:
            self.assertFalse(match(F["cp03"], line, [1]))
        self.assertTrue(match(F["cp03"], "1 1.0", [1]))
        self.assertFalse(match(P["cg12"], "1 1000001", [1000000.0]))
        self.assertTrue(match(F["cg01"], "1 -0.0000009", [0.0]))

    def test_worker_inputs_only(self):
        for t in [*P.values(), *F.values()]:
            packet = t.packet(t.correct, range(t.dev), "release")
            self.assertEqual(set(packet), {"files", "stdin", "mode", "lang"})
            self.assertFalse(any("reference/" in x for x in packet["files"]))
            if not t.task:
                self.assertEqual(len(packet["stdin"].splitlines()), 4)

    def test_bad_output_and_worker_error(self):
        t = P["py11"]
        self.assertEqual(
            evaluate.batch(t, t.correct, lambda _: dict(status="ok", stdout=""), "development")[
                "status"
            ],
            "bad_output",
        )
        with self.assertRaises(InfrastructureError):
            evaluate.batch(t, t.correct, lambda _: dict(status="no_image"), "development")
        with self.assertRaises(InfrastructureError):
            evaluate.docker({}, evaluate.NATIVE)

    def test_checked_build_can_veto(self):
        t = P["cg12"]
        runner = mock_worker([t])

        def fixture(job):
            return (
                runner(job)
                if job["mode"] == "release"
                else dict(status="run_error", details="assertion")
            )

        rec = evaluate.batch(t, t.correct, fixture, "development")
        self.assertEqual(rec["failed"], list(range(4)))
        self.assertEqual(rec["status"], "run_error")
        self.assertIn("assertion", evaluate.feedback(t.editable, rec))

    @unittest.skipUnless(shutil.which("cmake") and shutil.which("ninja"), "requires CMake and Ninja")
    def test_pitched_buffer_bounds(self):
        # Only the bundled fixtures execute here. Check padded rows, missing
        # samples and invalid strides in the same checked build.
        cases = {
            "cp11": (["2 2 3 1 1 2 0 3 4 0", "2 2 3 2 1 2 0 3 4 0", "2 1 0 1"], "1 30"),
            "cv14": (["2 1 3 1 1 0 0 0 0 0 4 5 0", "2 1 3 1 1 0 0 0 0 0 4 5",
                      "2 1 0 1 1 0 0 0 0 0"], "2 0 1"),
        }
        for name, (inputs, expected) in cases.items():
            task = P[name]
            for label, files in [("starter", {k: task.base[k] for k in task.editable}),
                                 ("reference", task.correct)]:
                with self.subTest(project=name, build=label):
                    packet = task.packet(files, [], "checked")
                    packet["stdin"] = "".join(f"{len(line.split())} {line}\n" for line in inputs)
                    result = launch.run(packet)
                    self.assertEqual(result["status"], "ok", result["details"])
                    self.assertEqual(result["stdout"].splitlines(), [expected, "0", "0"])

    def test_actual_checked_worker(self):
        # Deliberately abort only in checked mode to verify assertion flags are effective.
        job = dict(
            files={"main.cpp": "#include <cassert>\nint main(){ assert(false); }"},
            stdin="",
            lang="cpp",
            mode="release",
        )
        self.assertEqual(launch.run(job)["status"], "ok")
        self.assertEqual(launch.run(dict(job, mode="checked"))["status"], "run_error")


class Decisions(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.items = [P[k] for k in ("cg11", "cp11", "cv11", "py11")]
        self.m = manifest(self.items)
        self.lookup = {t.prompt(): t for t in self.items}

    def generation(self, m, msgs):
        t = self.lookup[msgs[0]["content"]]
        return mock_reply(answer(t, len(msgs) > 1))

    def test_choice_before_hidden_and_resume(self):
        folder = self.root / "a"
        wk = mock_worker(self.items)
        calls = []
        probed = []

        def runner(job):
            t = next(
                t
                for t in self.items
                if t.lang == job["lang"]
                and job["files"]["probe." + t.lang] == t.base["probe." + t.lang]
            )
            if len(job["stdin"].splitlines()) == 20:
                self.assertTrue((folder / "decisions" / f"{t.id}-1.json").exists())
                if not probed:
                    probed.append(True)
                    raise KeyboardInterrupt
            return wk(job)

        def sample(m, msgs):
            calls.append([msg.copy() for msg in msgs])
            return self.generation(m, msgs)

        with patch.object(transport, "sample", side_effect=sample):
            with self.assertRaises(KeyboardInterrupt):
                run.execute(self.m, folder, self.items, False, runner)
            stats = run.execute(self.m, folder, self.items, True, runner)
        self.assertEqual(len(calls), 8)
        self.assertFalse(stats["timing"]["uninterrupted"])
        self.assertEqual(stats["policy"]["fixed"], 4)
        self.assertEqual(stats["direct"]["solved"], 0)
        self.assertEqual(stats["assisted"]["solved"], 4)
        self.assertEqual(stats["assisted"]["completion_tokens"], 256)
        self.assertEqual(stats["assisted"]["diagnostics"]["fail_to_pass_passed"], 4)
        for msgs in calls[1::2]:
            t = self.lookup[msgs[0]["content"]]
            self.assertEqual(len(msgs), 3)
            self.assertIn("Expected", msgs[2]["content"])
            self.assertIn(json.dumps(t.cases[1]), msgs[2]["content"])
            self.assertNotIn(json.dumps(t.cases[6]), msgs[2]["content"])
        reporting.load(folder)
        with self.assertRaises(ValueError):
            run.execute(self.m, folder, self.items, True, runner)
        reporting.archive(folder, self.root / "a.zip")
        with zipfile.ZipFile(self.root / "a.zip") as ar:
            self.assertIsNone(ar.testzip())
            self.assertIn("a/patches/cp11-1.diff", ar.namelist())
            ar.extractall(self.root / "extracted")
            reporting.load(self.root / "extracted/a")
        file = next((folder / "answers").glob("*.json"))
        file.write_text(file.read_text().replace("fixture", "changed"))
        with self.assertRaises(ValueError):
            reporting.load(folder)

    def test_dev_success_never_sees_hidden_feedback(self):
        with patch.object(
            transport,
            "sample",
            side_effect=lambda m, s: mock_reply(answer(self.lookup[s[0]["content"]])),
        ) as calls:
            stats = run.execute(
                self.m, self.root / "b", self.items, False, mock_worker(self.items, True)
            )
        self.assertEqual(calls.call_count, 4)
        self.assertEqual(stats["policy"]["hidden_misses_after_dev_pass"], 4)
        self.assertEqual(stats["assisted"]["solved"], 0)
        self.assertEqual(stats["policy"]["attempted"], 0)

    def test_truncation_cannot_replace_or_skip_cost(self):
        def sample(m, msgs):
            if len(msgs) > 1:
                return mock_reply("partial", "truncated")
            return self.generation(m, msgs)

        folder = self.root / "c"
        with patch.object(transport, "sample", side_effect=sample):
            stats = run.execute(self.m, folder, self.items, False, mock_worker(self.items))
        self.assertEqual(stats["policy"]["rejected"], 4)
        self.assertEqual(stats["assisted"]["completion_tokens"], 256)
        self.assertEqual(stats["policy"]["fixed"], 0)
        m, rows, _ = reporting.load(folder)
        self.assertTrue(all(x["selected"] == "direct" for x in rows))
        self.assertTrue(all(x["development"]["repair"]["status"] == "truncated" for x in rows))
        (folder / "results.jsonl").write_text("")
        with self.assertRaises(ValueError):
            reporting.load(folder)

    def test_mismatch_and_smoke_blocked(self):
        with patch.object(transport, "sample", side_effect=self.generation):
            for name, options in [
                ("a", {}),
                ("b", {}),
                ("x", dict(max_tokens=1024)),
                ("y", dict(smoke=True)),
            ]:
                run.execute(
                    manifest(self.items, **options),
                    self.root / name,
                    self.items,
                    False,
                    mock_worker(self.items),
                )
        result = reporting.compare(self.root / "a", self.root / "b")
        self.assertEqual(result["assisted"]["delta_B_minus_A_pp"], 0)
        for name in ("x", "y"):
            with self.assertRaises(ValueError):
                reporting.compare(self.root / "a", self.root / name)

    def test_function_policy_and_repeated_runs(self):
        items = [F[k] for k in sorted(cli.SMOKE)]
        lookup = {t.prompt(): t for t in items}
        m = manifest(items, track="functions", direct_only=True, repeats=3)
        with patch.object(
            transport,
            "sample",
            side_effect=lambda m, s: mock_reply(answer(lookup[s[0]["content"]])),
        ):
            stats = run.execute(m, self.root / "f", items, False, mock_worker(items))
        self.assertEqual(stats["direct"]["solved"], 12)
        self.assertEqual(stats["policy"]["total_calls"], 12)
        self.assertIsNone(stats["direct"]["pass_at_3"])
        self.assertNotIn("fail_to_pass_total", stats["direct"]["diagnostics"])

    def test_complete_cli_roundtrip_on_both_tracks(self):
        # Two synthetic policies and controlled responses. No network or execution of replies.
        for name, group in [("functions", F), ("projects", P)]:
            items = list(group.values())
            lookup = {t.prompt(): t for t in items}
            worker = mock_worker(items)
            info = {
                t.id: dict(
                    task=evaluate.task_info(t),
                    reference=dict(status="pass"),
                    baseline=dict(status="wrong_answer", failed=[1, 2, 5]),
                )
                for t in items
            }
            data = dict(
                seed=SEED,
                version=evaluate.VERSION,
                image="fixture",
                code=evaluate.code_id(),
                controls=info,
            )
            checks = self.root / (name + "-checks.json")
            checks.write_text(json.dumps(dict(data, digest=fingerprint(data))))
            names = [self.root / (name + "-fixture-" + k) for k in ("A", "B")]
            for i, out in enumerate(names):

                def response(m, msg, i=i, lookup=lookup):
                    t = lookup[msg[0]["content"]]
                    return mock_reply(answer(t, len(msg) > 1 or (i > 0 and int(t.id[-1]) % 2 == 0)))

                with (
                    patch.object(evaluate, "image_id", return_value="fixture"),
                    patch.object(
                        evaluate, "docker", side_effect=lambda job, im, worker=worker: worker(job)
                    ),
                    patch.object(transport, "sample", side_effect=response),
                    redirect_stdout(StringIO()),
                ):
                    cli.main(
                        [
                            "run",
                            "--track",
                            name,
                            "--model",
                            "fixture",
                            "--base-url",
                            "http://127.0.0.1:8080/v1",
                            "--checks",
                            str(checks),
                            "--out",
                            str(out),
                        ]
                    )
                    cli.main(["report", str(out)])
                    cli.main(["pack", str(out), "--out", str(out) + ".zip"])
                with zipfile.ZipFile(str(out) + ".zip") as zipped:
                    self.assertIsNone(zipped.testzip())
                    zipped.extractall(self.root / "roundtrip")
                _, rows, stats = reporting.load(self.root / "roundtrip" / out.name)
                self.assertEqual(len(rows), len(items))
                self.assertEqual(stats["assisted"]["solved"], len(items))
            html = self.root / (name + "-paired.html")
            with redirect_stdout(StringIO()):
                cli.main(["compare", *map(str, names), "--html", str(html)])
            self.assertIn("After the repair policy", html.read_text())

    def test_actual_public_repair_python(self):
        t = P["py11"]
        folder = self.root / "e"
        for name in ("answers", "development", "decisions", "patches"):
            (folder / name).mkdir(parents=True)
        allowed = {}
        for files in [t.correct, {k: t.base[k] for k in t.editable}]:
            for indices in [range(t.dev), range(t.dev, len(t.cases))]:
                job = t.packet(files, indices, "release")
                allowed[fingerprint(job)] = job

        def exact_only(job):
            fixed = allowed[fingerprint(job)]
            self.assertEqual(fixed, job)
            return launch.run(fixed)

        with patch.object(transport, "sample", side_effect=self.generation):
            row = run.trial(t, 1, self.m, folder, exact_only, dict(request_s=0, requests=0))
        self.assertFalse(row["direct"]["solved"])
        self.assertTrue(row["assisted"]["solved"])


class Endpoint(unittest.TestCase):
    @unittest.skipUnless(shutil.which("node"), "needs Linux Node to mock WSL interop")
    def test_loopback_node_http(self):
        calls = []

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def do_GET(self):
                calls.append((self.headers["Host"], self.path))
                self.send_response(200)
                self.end_headers()
                self.wfile.write(b'{"data":[]}')

            def do_POST(self):
                payload = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                calls.append((self.headers["Host"], self.path, payload))
                self.send_response(200)
                self.end_headers()
                self.wfile.write(
                    json.dumps(
                        dict(
                            model="fixture",
                            choices=[dict(message=dict(content="test"), finish_reason="stop")],
                        )
                    ).encode()
                )

        node = shutil.which("node")
        real = subprocess.run

        def local(cmd, **opts):
            self.assertEqual(cmd[0], "node.exe")
            return real([node, *cmd[1:]], **opts)

        with HTTPServer(("127.0.0.1", 0), Handler) as server:
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            base = f"http://127.0.0.1:{server.server_port}/v1"
            try:
                with (
                    patch.object(transport.subprocess, "run", side_effect=local),
                    patch.dict("os.environ", {"LEB_API_KEY": ""}),
                ):
                    self.assertEqual(transport.request(base, True, "models", 3), {"data": []})
                    m = manifest([], windows=True, base_url=base)
                    msg = [dict(role="user", content="Δ tiling")]
                    self.assertEqual(transport.sample(m, msg)["content"], "test")
            finally:
                server.shutdown()
                thread.join()
        self.assertEqual(calls[0], (f"127.0.0.1:{server.server_port}", "/v1/models"))
        self.assertEqual(calls[1][2]["messages"], msg)

    def test_local_only(self):
        for url in [
            "http://192.0.2.1:8000/v1",
            "http://name:pass@127.0.0.1:80/v1",
            "http://127.0.0.1:0/v1",
        ]:
            with self.assertRaises(ValueError):
                transport.check_url(url, True)

    def test_wrong_model_and_invalid_response_stop(self):
        for response in [{}, dict(model="wrong", choices=[dict(message=dict(content="x"))])]:
            with patch.object(transport, "request", return_value=response):
                with self.assertRaises(InfrastructureError):
                    transport.sample(manifest([]), [])

    def test_control_report_binding(self):
        t = P["py11"]
        with tempfile.TemporaryDirectory() as td:
            out = Path(td) / "checks.json"
            evaluate.verify([t], SEED, evaluate.NATIVE, out)
            with self.assertRaises(ValueError):
                evaluate.verified(out, [t], SEED, evaluate.NATIVE)
            with self.assertRaises(ValueError):
                evaluate.verified(out, [t], SEED, "different-image")
            with self.assertRaises(ValueError):
                evaluate.verify([t], SEED, evaluate.NATIVE, out)


if __name__ == "__main__":
    unittest.main()
