"""Orchestration and numerical judging. Only bundled fixtures may be run natively."""
import json
import math
import os
from pathlib import Path
import re
import subprocess
import tempfile
import uuid

from worker import run as worker

IMAGE = "local-engineering-bench:1"
SOURCE_LIMIT = 128*1024
ROOT = Path(__file__).resolve().parents[1]


class InfrastructureError(RuntimeError):
    """Invalidate the run. Never convert these to a failed model answer."""


def extract_code(msg):
    """One deterministic extraction rule for all models."""
    msg = re.sub(r"^\s*<think>.*?</think>\s*","",msg,count=1,flags=re.S).strip()
    blocks = re.findall(r"```[^\n]*\n(.*?)```",msg,re.S)
    if len(blocks)>1 or (not blocks and "```" in msg):
        return ""
    return (blocks[0] if blocks else msg).strip()


def packet(t,src,public=False):
    """The driver contains the API and serialization rules, never the answer key."""
    cases = t.cases[:2] if public else t.cases
    fn = t.oracle.__name__
    if not t.cpp:
        driver = f"""
import json as _leb_json, sys as _leb_sys
for _leb_line in _leb_sys.stdin:
    _leb_out = {fn}(*_leb_json.loads(_leb_line))
    if not isinstance(_leb_out, list) or not all(type(v) in (float,int) for v in _leb_out):
        raise TypeError("expected a list of numbers")
    print(len(_leb_out), *_leb_out)
"""
        inputs = "".join(json.dumps(c)+"\n" for c in cases)
    else:
        types = [arg.split()[0] for arg in t.cpp.split("(")[1].rstrip(")").split(", ")]
        decl = []
        for i,typ in enumerate(types):
            if typ=="int":
                decl.append(f"int v{i}; std::cin >> v{i};")
            else:
                decl.append(f"int n{i}; std::cin >> n{i}; {typ} v{i}(n{i}); for(auto& x:v{i}) std::cin >> x;")
        arglist = ",".join("v"+str(i) for i in range(len(types)))
        driver = """
#include <iostream>
#include <iomanip>
#include <vector>
#include <type_traits>
int main() {
    int count; std::cin >> count;
    while(count--) {
        """+"\n        ".join(decl)+f"""
        auto answer = {fn}({arglist});
        static_assert(std::is_same_v<decltype(answer),{t.cpp.split()[0]}>);
        std::cout << std::setprecision(17) << answer.size();
        for(const auto& x:answer) std::cout << " " << x;
        std::cout << '\\n';
    }}
}}
"""
        lines = [str(len(cases))]
        for c in cases:
            for a in c:
                lines.append(" ".join(map(str,[len(a),*a])) if isinstance(a,list) else str(a))
        inputs = "\n".join(lines)+"\n"
    return dict(lang=t.lang,program=src+"\n"+driver,stdin=inputs)


def resolve_image():
    try:
        p = subprocess.run(["docker","image","inspect","--format","{{.Id}}",IMAGE],
                           capture_output=True,text=True,timeout=20,check=True)
    except (OSError,subprocess.SubprocessError) as e:
        raise InfrastructureError("Docker unavailable or worker missing. Build it as described in README.md.") from e
    key = p.stdout.strip()
    if not re.fullmatch("sha256:[a-f0-9]{64}",key):
        raise InfrastructureError("Could not verify local image ID")
    return key


def docker_run(job,image):
    name = "leb-"+uuid.uuid4().hex
    cmd = ["docker","run","--rm","--pull=never","--init","--name",name,"-i","--network=none",
           "--read-only","--tmpfs","/tmp:rw,exec,nosuid,nodev,size=128m,mode=1777",
           "--user","65534:65534","--pids-limit=64","--cap-drop=ALL","--security-opt=no-new-privileges",
           "--memory=1g","--memory-swap=1g","--cpus=2","--log-driver=none",image]
    try:
        with tempfile.TemporaryFile() as out:
            p = subprocess.run(cmd,input=json.dumps(job).encode(),stdout=out,stderr=subprocess.PIPE,timeout=55)
            if p.returncode!=0:
                raise InfrastructureError(f"Worker exited {p.returncode}. {p.stderr[:400]!r}")
            out.seek(0)
            response = json.loads(out.read(2*1024*1024))
            if not isinstance(response,dict) or "status" not in response:
                raise ValueError("Malformed worker response")
            return response
    except (subprocess.TimeoutExpired,KeyboardInterrupt) as e:
        subprocess.run(["docker","rm","-f",name],timeout=15,capture_output=True)
        raise InfrastructureError("Container interrupted or exceeded worker deadline") from e
    except (ValueError,OSError) as e:
        raise InfrastructureError(f"Worker I/O failed. {e}") from e


def judge(t,record,public=False):
    """Only supplied cases are graded. No candidate code is loaded into the judge."""
    answers = t.expected[:2] if public else t.expected
    res = {k:v for k,v in record.items() if k!="stdout"}
    res.update(passed=0, total=len(answers), public_passed=0, failed_cases=[], solved=False)
    if res["status"]!="ok":
        return res
    lines = record["stdout"].splitlines()
    if len(lines)!=len(answers):
        res.update(status="bad_output",details=f"Expected {len(answers)} lines, got {len(lines)}")
        return res
    worst, errors, values = 0.0,0,0
    for i,(line,ref) in enumerate(zip(lines,answers)):
        try:
            fields = line.split()
            if int(fields[0])!=len(fields)-1 or len(fields)-1!=len(ref):
                raise ValueError("length mismatch")
            row = [float(x) for x in fields[1:]]
            if any(not math.isfinite(x) or abs(x)>1e100 for x in row):
                raise ValueError("invalid number")
            ok = True
            for got,want in zip(row,ref):
                diff = abs(got-want)
                worst = max(worst,diff)
                values += 1
                if diff > (1e-6+1e-6*abs(want) if t.floating else 0):
                    ok = False
                    errors += 1
        except (IndexError,ValueError,OverflowError):
            ok = False
        if ok:
            res["passed"] += 1
            res["public_passed"] += int(i<2)
        else:
            res["failed_cases"].append(i)
            if i<2:
                res.setdefault("example_failure",f"Example {i+1} expected {ref}, received (length then values) {line[:384]}")
    good = res["passed"]==res["total"]
    res.update(solved=good,status="pass" if good else "wrong_answer",max_abs_error=worst if values else None,
               compared_values=values,wrong_values=errors)
    return res


def evaluate(t,src,runner,public=False):
    if not src or len(src.encode("utf8",errors="replace"))>SOURCE_LIMIT:
        return judge(t,{"status":"format_error"},public)
    return judge(t,runner(packet(t,src,public)),public)


def fixture(t,broken=False,image=None):
    """The native path is restricted to fixed, bundled code."""
    source = t.wrong_solution() if broken else t.reference()
    runner = worker.run if image is None else lambda job: docker_run(job,image)
    return evaluate(t,source,runner)
