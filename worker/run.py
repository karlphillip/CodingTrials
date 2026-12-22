"""One job per disposable Linux worker. No expected values are sent to this process."""
import json
import os
from pathlib import Path
import resource
import signal
import subprocess
import sys
import tempfile
import time

MAX_OUTPUT = 256 * 1024


def limits():
    resource.setrlimit(resource.RLIMIT_CORE, (0,0))
    resource.setrlimit(resource.RLIMIT_FSIZE, (16*1024*1024,)*2)
    resource.setrlimit(resource.RLIMIT_NOFILE, (128,128))


def execute(args, cwd, stdin, timeout, failure):
    env = {"PATH":"/usr/bin:/bin", "PYTHONHASHSEED":"0", "LANG":"C", "HOME":str(cwd)}
    start = time.monotonic()
    with tempfile.TemporaryFile() as stdout, tempfile.TemporaryFile() as stderr:
        p = subprocess.Popen(args,stdin=subprocess.PIPE,stdout=stdout,stderr=stderr,cwd=cwd,
                             preexec_fn=limits,env=env,start_new_session=True)
        status = "ok"
        try:
            p.communicate(stdin.encode(),timeout=timeout)
        except subprocess.TimeoutExpired:
            status = failure.replace("_error","_timeout")
        finally:
            try:
                os.killpg(p.pid,signal.SIGKILL)
            except ProcessLookupError:
                pass
            p.wait()
        elapsed = round(time.monotonic()-start,6)
        stdout.seek(0)
        stderr.seek(0)
        data = stdout.read(MAX_OUTPUT+1)
        err = stderr.read(2048).decode("utf8","replace")
        if status=="ok" and p.returncode:
            status = failure
        if status=="ok" and len(data)>MAX_OUTPUT:
            status = "output_limit"
        return dict(status=status,seconds=elapsed,stdout=data[:MAX_OUTPUT].decode("utf8","replace"),
                    details=err,exit_code=p.returncode)


def run(job):
    cpp = job["lang"]=="cpp"
    with tempfile.TemporaryDirectory() as td:
        folder = Path(td)
        name = "candidate.cpp" if cpp else "candidate.py"
        (folder/name).write_text(job["program"],encoding="utf-8")
        py = [sys.executable,"-B","-S","-P"]
        build = (["g++","-std=c++20","-O2","-pedantic-errors","-fmax-errors=4",name,"-o","solution"]
                 if cpp else py+["-m","py_compile",name])
        check = execute(build,folder,"",30,"build_error")
        check["build_s"] = check.pop("seconds")
        if check["status"]!="ok":
            check["stdout"]=""
            return check
        result = execute(["./solution"] if cpp else py+[name],folder,job["stdin"],5,"run_error")
        result["build_s"] = check["build_s"]
        result["run_s"] = result.pop("seconds")
        return result


if __name__=="__main__":
    print(json.dumps(run(json.load(sys.stdin)),allow_nan=False))
