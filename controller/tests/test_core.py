"""V3 verification. Fixture replies are compared as bytes, never executed on the host."""

import io
import json
import os
import tempfile
import unittest
import zipfile
from collections import Counter
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

import codingtrials
from bench.tasks import DOMAINS, fingerprint
from engineering import evaluate, run, transport
from controller.tests.test_lab import answer, mock_reply, mock_worker
from tools import operations
from controller.core import cli, protocol, results, runner
from controller.core.catalog import CORE, DEV, EXTRA, TOTAL, suite

IMAGE = "sha256:" + "a"*64
PROJECTS = suite()
BY_ID = {t.id:t for t in PROJECTS}


def fixture_receipt():
    # Deliberately use the real schema with a fixture-only Docker identity.
    controls = {}
    for t in PROJECTS:
        controls[t.id] = {"reference":{m:[] for m in t.modes},
                          "baseline":{m:[1, 5, CORE] for m in t.modes}}
    body = dict(version=protocol.VERSION, code=protocol.code_id(), image=IMAGE,
                tasks=[protocol.descriptor(t) for t in PROJECTS], controls=controls)
    path = protocol.receipt_path(body["code"], IMAGE)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(dict(body,digest=fingerprint(body))))
    return path


class Contracts(unittest.TestCase):
    def test_domain_and_language_balance(self):
        self.assertEqual(len(PROJECTS), 64)
        self.assertEqual(len({t.id for t in PROJECTS}),64)
        self.assertEqual(set(BY_ID), set(EXTRA))
        self.assertEqual(Counter(t.domain for t in PROJECTS), {d:16 for d in DOMAINS})
        self.assertEqual(Counter(t.lang for t in PROJECTS), {"py":32,"cpp":32})
        self.assertGreaterEqual(sum(len(t.editable)>1 for t in PROJECTS), 10)
        self.assertEqual(Counter(t.domain for t in suite(True)), {d:1 for d in DOMAINS})
        for d in DOMAINS:
            self.assertEqual(Counter(t.difficulty for t in PROJECTS if t.domain==d),
                             {"Intermediate":4, "Advanced":6, "Expert":6})

    def test_prompt_and_partitions(self):
        self.assertEqual(evaluate.code_id(), operations.V2_RELEASE)
        for t in PROJECTS:
            self.assertEqual((t.dev,len(t.cases),len(t.expected)),(4,28,28))
            self.assertEqual(len({fingerprint(a) for a in t.cases}),TOTAL)
            # Vary behavior, not just coordinates or IDs in the parametrized inputs.
            outcomes = Counter(fingerprint(y) for y in t.expected)
            self.assertLessEqual(max(outcomes.values()), TOTAL//4, t.id)
            self.assertEqual(t.parse(answer(t)),t.correct)
            self.assertIsNone(t.parse("@@ ../outside.py\nx=1"))
            self.assertNotEqual(t.parse(answer(t,False)),t.correct)
            self.assertEqual(t.modes,["release","checked"] if t.lang=="cpp" else ["release"])
            job = t.packet(t.correct,range(DEV,TOTAL),"release")
            self.assertEqual(set(job),{"files","stdin","lang","mode"})
            self.assertEqual(job["stdin"].count("\n"),24)
            self.assertEqual(t.prompt().count(" -> "),2,t.id)
            self.assertNotIn("def "+t.id+"(",t.prompt())

    def test_boundary_witnesses(self):
        self.assertEqual(BY_ID["cg46"].expected[1][-1],-1)
        self.assertEqual(BY_ID["cg46"].expected[-2], [])
        self.assertEqual(BY_ID["cg46"].expected[-1], [1,0,0,-1])
        self.assertEqual(BY_ID["cv36"].expected[-2], [0,1,2])
        self.assertEqual(BY_ID["cv46"].expected[-2], [4,1,4,0])
        self.assertEqual(BY_ID["cg41"].expected[-1], [-1,-2,0,-2,-3,0,-3,-4,0,-4,-5,0])
        self.assertEqual(BY_ID["cp33"].expected[-2], [-2,4])
        self.assertEqual(BY_ID["cg42"].expected[-2], [0,1,1,1])
        self.assertEqual(BY_ID["py35"].expected[-1], [8])
        self.assertEqual(BY_ID["py36"].expected[-1], [1,-1,1])
        self.assertEqual(BY_ID["py45"].expected[-2], [0,2])
        self.assertEqual(BY_ID["py37"].expected[-1], [2,0,0,-1,3,-1])

    def test_control_requires_both_preservation_inputs_and_stress_failures(self):
        for invalid in ([0,1,7,19], [1,5,16,19], [1,8,17,21], [4,20], [1,4], [1,20], [1,9,28]):
            with self.assertRaises(ValueError):
                protocol.check_failures(invalid)
        protocol.check_failures([2,4,27])

    def test_numeric_measurements_are_separate_from_verdicts(self):
        t = BY_ID["cv36"]
        lines = [" ".join(map(str,[len(v),*v])) for v in t.expected[DEV:]]
        lines[-2] = "3 0 0 2"
        stats = runner.numeric(t,dict(status="ok",stdout="\n".join(lines)))
        self.assertEqual(stats["wrong_values"],1)
        self.assertEqual(stats["max_abs_error"],1)
        lines[-2] = "3 nan 1 2"
        lines[-1] = "0"
        stats = runner.numeric(t,dict(status="ok",stdout="\n".join(lines)))
        self.assertEqual((stats["invalid_values"],stats["shape_mismatches"]),(1,1))
        self.assertEqual(runner.numeric(t,dict(status="run_error")),{"status":"run_error"})

    def test_memory_unknown_and_invalid(self):
        with patch.object(runner.shutil,"which",return_value=None):
            monitor = runner.Memory("auto",0)
            monitor.begin()
            monitor.finish()
            self.assertEqual(monitor.data()["samples"],[])
            self.assertEqual(monitor.reason,"unavailable")
        with patch.object(runner.subprocess,"run") as child:
            child.return_value.stdout = "22001, 24463\n"
            self.assertEqual(runner.sample_memory("nvidia-smi","0"), (22001,24463))
            child.return_value.stdout = "99999, 24463\n"
            with self.assertRaises(ValueError):
                runner.sample_memory("nvidia-smi","0")


class Workflow(unittest.TestCase):
    def setUp(self):
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.dict(os.environ,{},clear=True))
        self.enterContext(patch.object(protocol,"RECEIPTS",self.home/"checks"))
        self.enterContext(patch.object(protocol,"RUNS",self.home/"runs"))
        self.enterContext(patch.object(operations,"linux_engine"))
        self.enterContext(patch.object(evaluate,"image_id",return_value=IMAGE))
        self.stdout = self.enterContext(redirect_stdout(io.StringIO()))
        self.path = fixture_receipt()
        self.params = ["--model","fixture","--base-url","http://127.0.0.1:8000/v1",
                       "--context","131072","--transport","direct","--gpu","off"]

    def args(self,label="A",*more):
        return cli.parser(Path).parse_args(["run",label,*self.params,*more])

    def test_plan_and_receipt(self):
        with patch.object(operations,"discover") as discover, patch.object(transport,"sample") as sample:
            self.assertEqual(codingtrials.main(["v3","run","test",*self.params,"--plan"]),0)
            plan=json.loads(self.stdout.getvalue())
            self.assertEqual((plan["direct_budget"],plan["repair_budget"],plan["requests_sent"]),(192,192,0))
            self.assertFalse(protocol.RUNS.exists())
            discover.assert_not_called()
            sample.assert_not_called()
        with self.assertRaises(ValueError):
            protocol.verify(evaluate.NATIVE)
        with self.assertRaises(ValueError):
            protocol.verify("sha256:"+"b"*64)
        raw=results.read(self.path)
        raw.pop("digest")
        raw["controls"]["cp32"]["baseline"]["checked"]=[]
        self.path.write_text(json.dumps(dict(raw,digest=fingerprint(raw))))
        with self.assertRaisesRegex(ValueError,"Invalid controls"):
            protocol.verify(IMAGE)

    def test_truncation_and_rejected_repair_keep_both_request_costs(self):
        m,items,folder,_=protocol.plan(self.args("reject","--smoke"))
        worker=mock_worker(items)
        lookup={t.prompt():t for t in items}
        def responder(m,messages):
            t=lookup[messages[0]["content"]]
            if len(messages)==1:
                return mock_reply(answer(t,False))
            return mock_reply("", "truncated")
        with patch.object(transport,"sample",side_effect=responder), \
             patch.object(evaluate,"docker",side_effect=lambda job,im:worker(job)):
            stats=runner.execute(m,folder,items)
        self.assertEqual(stats["policy"]["rejected"],4)
        self.assertEqual(stats["policy"]["total_calls"],8)
        self.assertEqual(stats["assisted"]["completion_tokens"],256)
        self.assertEqual(stats["direct"]["completion_tokens"],128)
        self.assertEqual(stats["assisted"]["score"],0)
        self.assertEqual(results.load(folder)[2],stats)

    def test_wrong_live_context(self):
        listing={"data":[dict(id="fixture",context_length=32768)]}
        with patch.object(operations,"discover",return_value=listing), patch.object(transport,"sample") as sample:
            with self.assertRaisesRegex(ValueError,"context"):
                runner.benchmark(self.args())
            sample.assert_not_called()
        self.assertFalse(protocol.RUNS.exists())

    def test_all_trials_and_comparison(self):
        m,items,folder,archive=protocol.plan(self.args())
        lookup={t.prompt():t for t in items}
        worker=mock_worker(items)
        def responder(m,messages):
            t=lookup[messages[0]["content"]]
            return mock_reply(answer(t, len(messages)>1 or t.id!="cp33"))
        with patch.object(transport,"sample",side_effect=responder) as sample, \
             patch.object(evaluate,"docker",side_effect=lambda job,im:worker(job)):
            stats=runner.execute(m,folder,items)
            self.assertEqual(sample.call_count,195)
        self.assertEqual(stats["policy"]["fixed"],3)
        self.assertEqual(stats["assisted"]["reliable_projects"],64)
        self.assertEqual(stats["direct"]["reliable_projects"],63)
        self.assertEqual(stats["assisted"]["score"],100.)
        self.assertIsNone(stats["memory"]["peak_used_mib"])
        self.assertEqual(results.load(folder)[2],stats)
        results.pack(folder,archive)
        with zipfile.ZipFile(archive) as z:
            self.assertIsNone(z.testzip())
            self.assertIn(folder.name+"/report.html",z.namelist())
            self.assertEqual(sum("/answers/" in x for x in z.namelist()),195)
        with self.assertRaises(FileExistsError):
            results.pack(folder,archive)
        with self.assertRaisesRegex(ValueError,"Same run"):
            results.compare(folder,folder)
        with patch.object(operations,"discover") as discover:
            with self.assertRaisesRegex(ValueError,"context"):
                runner.benchmark(self.args("B","--context","32768","--match",str(folder)))
            discover.assert_not_called()
        other,items2,b,_=protocol.plan(self.args("B","--match",str(folder)))
        missed=mock_worker(items,hidden_miss=True)
        with patch.object(transport,"sample",side_effect=responder), \
             patch.object(evaluate,"docker",side_effect=lambda job,im:missed(job)):
            runner.execute(other,b,items2)
        pair=results.compare(folder,b,self.home/"paired.html")
        self.assertEqual(pair["assisted"]["delta_B_minus_A_pp"],-100.)
        self.assertIn("CODINGTRIALS", (self.home/"paired.html").read_text())
        self.assertIn("Reliability and stress tests", (folder/"report.html").read_text())
        (folder/"report.html").write_text("edited")
        with self.assertRaisesRegex(ValueError,"evidence changed"):
            results.load(folder)

    def test_resume_and_stress_only_miss(self):
        m,items,folder,_=protocol.plan(self.args("sm","--smoke"))
        worker=mock_worker(items)
        lookup={t.prompt():t for t in items}
        counts=Counter()
        def responder(m,messages):
            t=lookup[messages[0]["content"]]
            counts[t.id]+=1
            return mock_reply(answer(t))
        def grade(job,im):
            data=worker(job).copy()
            if job["stdin"].count("\n")==TOTAL-DEV:
                lines=data["stdout"].splitlines()
                lines[-1]="1 -9999999"
                data["stdout"]="\n".join(lines)+"\n"
            return data
        with patch.object(transport,"sample",side_effect=responder):
            with patch.object(evaluate,"docker",side_effect=RuntimeError("interrupted")):
                with self.assertRaisesRegex(RuntimeError,"interrupted"):
                    runner.execute(m,folder,items)
            self.assertEqual(sum(counts.values()),1)
            with patch.object(evaluate,"docker",side_effect=grade):
                stats=runner.execute(m,folder,items,True)
        self.assertEqual(sum(counts.values()),4)
        self.assertEqual(stats["direct"]["robustness"]["core_solved"],4)
        self.assertEqual(stats["direct"]["robustness"]["retained"],0)
        self.assertEqual(stats["assisted"]["development_pass_hidden_fail"],4)
        self.assertFalse(stats["timing"]["uninterrupted"])
        with self.assertRaisesRegex(ValueError,"Smoke"):
            results.compare(folder,folder)
        with self.assertRaisesRegex(ValueError,"complete"):
            runner.execute(m,folder,items,True)
