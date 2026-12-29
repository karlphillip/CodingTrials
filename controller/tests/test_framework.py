"""Standard library tests. Only fixed bundled source runs natively."""
import contextlib
import io
import json
import math
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
import tempfile
import threading
import unittest
from unittest.mock import patch
from bench import cli, endpoint, grader, score
from bench.tasks import suite, fingerprint, DOMAINS
from worker import run as worker

TASKS = {t.id:t for t in suite()}


def sample_run(label,passing,repeats=1):
    tasks = [dict(id=t.id,domain=t.domain,lang=t.lang,count=20) for t in TASKS.values()]
    p = dict(stages=["direct"],repeats=repeats,tasks=tasks)
    manifest = dict(label=label,protocol=p,protocol_id=fingerprint(p))
    rows = []
    for key in TASKS:
        for i in range(1,repeats+1):
            good = passing(key,i)
            g = dict(solved=good,status="pass" if good else "wrong_answer",passed=20 if good else 19,total=20)
            rows.append(dict(id=key,trial=i,direct=g))
    return manifest,rows


class SuiteTests(unittest.TestCase):
    def test_balance(self):
        self.assertEqual(len(TASKS),24)
        for d in DOMAINS:
            self.assertEqual(sum(t.domain==d for t in TASKS.values()),6)
        self.assertEqual(sum(t.lang=="cpp" for t in TASKS.values()),12)
        for t in TASKS.values():
            self.assertEqual(len(t.cases),20)
            self.assertNotEqual(t.reference(),t.wrong_solution())
            self.assertNotIn(t.reference(),t.prompt())

    def test_seed_leaves_prompt_stable(self):
        for t,new,same in zip(TASKS.values(),suite(1234),suite()):
            self.assertEqual(t.prompt(),new.prompt())
            self.assertNotEqual(t.cases[4:],new.cases[4:])
            self.assertEqual(t.expected,same.expected)

    def test_fixed_anchors(self):
        # Independent literal target for a boundary case in each problem.
        known = dict(py01=[1,2,-1],py02=[1,94,0,1,1],py03=[2,0,3,4,1],py04=[2,2,2,14],
            py05=[1,3],py06=[0]*4,cp01=[0,-32768,-65536,-32769,-65537],cp02=[-1,2,0],
            cp03=[131070,256],cp04=[0,2,4,5],cp05=[14,11,14,15],cp06=[1,1,3,4],
            cv01=[3,1,4,2],cv02=[0,0,2,2,5],cv03=[0,1],cv04=[-1,-1,2.25,4.1],
            cv05=[0,0,0,-380,0,0],cv06=[-1]*6+[0]*3+[-1]*6,
            cg01=[math.sqrt(.5),math.sqrt(.5),0],cg02=[2,2,1,2],cg03=[1,0,0],
            cg04=[1,1,-1,-1],cg05=[2,2,-2,3],cg06=[0,0,-1,0,-1,-1])
        self.assertEqual(known.keys(),TASKS.keys())
        for key,row in known.items():
            ref = TASKS[key].expected[2]
            self.assertEqual(len(row),len(ref))
            for a,b in zip(row,ref):
                self.assertAlmostEqual(a,b,msg=key)

    def test_extraction(self):
        self.assertEqual(grader.extract_code("<think>x</think>\n```cpp\nabc\n```"),"abc")
        self.assertFalse(grader.extract_code("```\na\n```\n```\nb\n```"))

    def test_numeric_contract(self):
        t = TASKS["cv01"]
        def ok(line):
            return grader.judge(t,dict(status="ok",stdout=line+"\n1 10\n"),True)["solved"]
        self.assertTrue(ok("2 15.000001 10"))
        for bad in ["2 15.0001 10","2 nan 10","2 15 inf","2 15","1 15 10","0","2 15 10\n0"]:
            self.assertFalse(ok(bad))

    def test_only_inputs_sent(self):
        t = TASKS["cp01"]
        data = grader.packet(t,"// candidate",public=True)
        self.assertEqual(set(data),{"lang","stdin","program"})
        self.assertNotIn("65537",data["stdin"]+data["program"])
        self.assertEqual(data["stdin"].splitlines()[0],"2")

    def test_syntax_and_timeout(self):
        result = worker.run(dict(lang="py",program="def bad",stdin=""))
        self.assertEqual(result["status"],"build_error")
        with tempfile.TemporaryDirectory() as d:
            timeout = worker.execute(["/bin/sleep","1"],d,"",.03,"run_error")
            self.assertEqual(timeout["status"],"run_timeout")


class ScoreTests(unittest.TestCase):
    def test_score_counts_tasks(self):
        a = sample_run("A",lambda k,n:k.startswith("py"))
        sc = score.summary(*a,"direct")
        self.assertEqual(sc["score"],25)
        self.assertEqual(sc["domains"]["Python"]["score"],100)
        self.assertEqual(sc["languages"]["py"]["score"],50)
        self.assertEqual(sc["case_score"],96.25)

    def test_repetition(self):
        a = sample_run("A",lambda k,n:n==1,4)
        sc = score.summary(*a,"direct")
        self.assertEqual((sc["score"],sc["pass_at_3"],sc["always_solved"]),(25,75,0))

    def test_unmatched_and_partial(self):
        a = sample_run("A",lambda k,n:True)
        b = sample_run("B",lambda k,n:True,2)
        with self.assertRaises(ValueError):
            score.paired(a,b,"direct")
        a[1][-1] = a[1][0]
        with self.assertRaises(ValueError):
            score.validate(*a)

    def test_paired(self):
        a = sample_run("A",lambda k,n:False)
        b = sample_run("B",lambda k,n:k.startswith("cg"))
        v = score.paired(a,b,"direct",200)
        self.assertEqual(v["delta_B_minus_A_pp"],25)
        self.assertEqual(v["exact_two_sided_mcnemar_p"],.03125)
        self.assertEqual(len(v["tasks_B_higher"]),6)

    def test_truncation(self):
        m = dict(model="fixture",base_url="unused",protocol=dict(temperature=0,max_tokens=1,timeout_s=2))
        with patch.object(endpoint,"call",return_value=dict(choices=[dict(message=dict(content="x"),finish_reason="length")])):
            self.assertEqual(endpoint.sample(m,[])["failure"],"truncated")
        with patch.object(endpoint,"call",side_effect=endpoint.Deadline):
            self.assertEqual(endpoint.sample(m,[])["failure"],"generation_timeout")
        with patch.object(endpoint,"call",return_value={}):
            with self.assertRaises(grader.InfrastructureError):
                endpoint.sample(m,[])


class Integration(unittest.TestCase):
    def test_loopback_repair_resume_and_report(self):
        # This HTTP server serves only exact bundled fixtures. No network response
        # can become a native program unless it matches a fixed job byte for byte.
        tasks = [t for t in TASKS.values() if t.id in cli.SMOKE]
        by_prompt = {t.prompt():t for t in tasks}
        permitted = {fingerprint(job):job for t in tasks for src in (t.reference(),t.wrong_solution())
                     for public in (True,False) for job in [grader.packet(t,src.strip(),public),grader.packet(t,src,public)]}
        calls,trace = [],[]
        class MockHandler(BaseHTTPRequestHandler):
            def log_message(self,*a):
                pass
            def do_POST(self):
                req = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                msgs = req["messages"]
                t = by_prompt[msgs[0]["content"]]
                calls.append((self.path,req))
                trace.append((t.id,"revision" if len(msgs)>1 else "initial"))
                src = t.reference() if len(msgs)>1 else t.wrong_solution()
                data = json.dumps(dict(model="fixture",choices=[dict(message=dict(content=src),finish_reason="stop")],
                                       usage=dict(prompt_tokens=10,completion_tokens=25))).encode()
                self.send_response(200)
                self.send_header("Content-Length",str(len(data)))
                self.end_headers()
                self.wfile.write(data)
        def trusted_only(job,image):
            fixed = permitted[fingerprint(job)]
            self.assertEqual(fixed,job)
            if trace:
                public = (job["stdin"].startswith("2\n") if job["lang"]=="cpp"
                          else len(job["stdin"].splitlines())==2)
                trace.append((trace[-1][0],"example" if public else "full"))
            return worker.run(fixed)
        with HTTPServer(("127.0.0.1",0),MockHandler) as server,tempfile.TemporaryDirectory() as td:
            thread = threading.Thread(target=server.serve_forever,daemon=True)
            thread.start()
            directory = Path(td)/"test"
            args = ["run","--smoke","--repair","--base-url",f"http://127.0.0.1:{server.server_port}/v1",
                    "--model","fixture","--out",str(directory)]
            try:
                with patch.object(grader,"resolve_image",return_value="fixture"), \
                     patch.object(grader,"docker_run",side_effect=trusted_only), \
                     contextlib.redirect_stdout(io.StringIO()):
                    original = endpoint.trial
                    def interrupt(t,n,m,f,runner):
                        if len(calls)>=2:
                            raise KeyboardInterrupt
                        return original(t,n,m,f,runner)
                    with patch.object(endpoint,"trial",side_effect=interrupt):
                        with self.assertRaises(KeyboardInterrupt):
                            cli.main(args)
                    self.assertFalse((directory/"complete.json").exists())
                    cli.main(args+["--resume"])
                    cli.main(["report",str(directory)])
                self.assertEqual(len(calls),8)
                # Resume performs a second Python + C++ reference preflight.
                self.assertEqual([x[1] for x in trace[5:7]],["full","full"])
                trace = trace[:5] + trace[7:]
                self.assertEqual(len(trace),20)
                for i in range(0,len(trace),5):
                    self.assertEqual([x[1] for x in trace[i:i+5]],
                                     ["initial","example","revision","full","full"])
                self.assertTrue(all(path=="/v1/chat/completions" for path,_ in calls))
                m,rows = score.load(directory)
                self.assertEqual(score.summary(m,rows,"direct")["score"],0)
                self.assertEqual(score.summary(m,rows,"revised")["score"],100)
                self.assertEqual(score.summary(m,rows,"revised")["completion_tokens"],200)
                self.assertEqual(json.loads((directory/"scores.json").read_text())["revised"]["fixed"],4)
                lines = (directory/"results.jsonl").read_text().splitlines()
                (directory/"results.jsonl").write_text("\n".join(lines[1:]))
                with self.assertRaises(ValueError):
                    score.load(directory)
            finally:
                server.shutdown()
                thread.join()


if __name__=="__main__":
    unittest.main()
