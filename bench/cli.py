import argparse
import hashlib
import json
import math
import os
from pathlib import Path
import platform
import random
import subprocess
import sys
import time
from . import endpoint, grader, score
from .tasks import suite, fingerprint, DOMAINS

VERSION = "1.0-pilot"
SMOKE = {"py01","cp03","cv06","cg06"}


def manifest_for(args,tasks,image):
    base = grader.ROOT
    files = sorted(list((base/"bench").glob("*.py"))+list((base/"worker").glob("*.py"))+[base/"worker/Dockerfile"])
    files = {f.relative_to(base).as_posix():hashlib.sha256(f.read_bytes()).hexdigest() for f in files}
    protocol = dict(version=VERSION,code=fingerprint(files),image=image,case_seed=args.seed,smoke=args.smoke,
                    max_tokens=args.max_tokens,temperature=args.temperature,timeout_s=args.timeout,
                    context=args.context,repeats=args.repeats,stages=["direct","revised"] if args.repair else ["direct"],
                    tasks=[dict(id=t.id,title=t.title,lang=t.lang,domain=t.domain,count=len(t.cases),
                                prompt=fingerprint(t.prompt()),cases=fingerprint([t.cases,t.expected])) for t in tasks])
    return dict(label=args.label or args.model,model=args.model,base_url=args.base_url.rstrip("/"),
                runtime=args.runtime,quantization=args.quant,hardware=args.hardware,system=platform.platform(),
                python=platform.python_version(),protocol=protocol,protocol_id=fingerprint(protocol))


def verify(args):
    image = grader.resolve_image() if args.docker else None
    results = []
    for t in suite(args.seed):
        if args.smoke and t.id not in SMOKE:
            continue
        a,b = grader.fixture(t,False,image),grader.fixture(t,True,image)
        ok = a["solved"] and b["status"]=="wrong_answer"
        print(f"{t.id}  reference {a['passed']:2}/{a['total']}   mutant {b['passed']:2}/{b['total']}  "
              f"{'OK' if ok else 'FAIL'}",flush=True)
        results.append(dict(id=t.id,reference=a,mutant=b,verified=ok))
    good = sum(r["verified"] for r in results)
    print(f"Verified {good}/{len(results)} controls. These are harness checks, not model scores.")
    if args.out:
        args.out.parent.mkdir(parents=True,exist_ok=True)
        if args.out.exists():
            raise ValueError("Control report already exists")
        compiler = None if image else subprocess.check_output(["g++","--version"],text=True).splitlines()[0]
        score.write_json(args.out,dict(version=VERSION,seed=args.seed,python=platform.python_version(),
                                       worker=image or "native-trusted-only",compiler=compiler,controls=results))
    if good!=len(results):
        raise grader.InfrastructureError("The grading environment did not pass control checks.")


def show(stats):
    for stage,v in stats.items():
        print(f"\n{stage}  {v['score']:.2f}/100    {v['solved']}/{v['attempts']} solved attempts")
        for d,c in v["domains"].items():
            print(f"  {d:10s} {c['score']:6.2f}   {c['solved']}/{c['attempts']}")
        print(f"  diagnostic case pass rate {v['case_score']:.2f}%")
        print(f"  generation {v['generation_total_s']} s total, {v['generation_median_s']} s median")
        if "fixed" in v:
            print(f"  fixed {v['fixed']}   regressed {v['regressed']}")


def run(args):
    if (min(args.max_tokens,args.repeats,args.timeout)<=0 or args.context<0
            or not math.isfinite(args.temperature) or not 0<=args.temperature<=2):
        raise ValueError("Invalid sampling or repetition parameters")
    image = grader.resolve_image()
    tasks = [t for t in suite(args.seed) if not args.smoke or t.id in SMOKE]
    manifest = manifest_for(args,tasks,image)
    folder = args.out
    rows = []
    if args.resume:
        if (folder/"complete.json").exists():
            raise ValueError("Already complete. Use report.")
        if json.loads((folder/"manifest.json").read_text())!=manifest:
            raise ValueError("Cannot resume after a configuration change")
        if (folder/"results.jsonl").exists():
            rows = [json.loads(s) for s in (folder/"results.jsonl").read_text().splitlines()]
    else:
        folder.mkdir(parents=True,exist_ok=False)
        (folder/"answers").mkdir()
        score.write_json(folder/"manifest.json",manifest)
    # Verify both toolchains before any inference. Full control suite is available under verify.
    for t in (next(t for t in tasks if t.lang==lang) for lang in ("py","cpp")):
        if not grader.fixture(t,False,image)["solved"]:
            raise grader.InfrastructureError(f"Worker failed preflight on {t.id}. Run verify --docker.")
    runner = lambda job: grader.docker_run(job,image)
    order = []
    for trial_no in range(1,args.repeats+1):
        block = tasks.copy()
        random.Random(f"{args.seed}-{trial_no}").shuffle(block)
        order.extend((t,trial_no) for t in block)
    if [(r["id"],r["trial"]) for r in rows]!=[(t.id,n) for t,n in order[:len(rows)]]:
        raise ValueError("Partial records do not match scheduled order")
    for t,n in order[len(rows):]:
        print(f"[{len(rows)+1}/{len(order)}] {t.id} trial {n}   {t.title}",end="  ",flush=True)
        start = time.monotonic()
        row = endpoint.trial(t,n,manifest,folder,runner)
        row["elapsed_s"] = round(time.monotonic()-start,4)
        rows.append(row)
        tmp = folder/"results.tmp"
        tmp.write_text("".join(json.dumps(r,allow_nan=False)+"\n" for r in rows))
        tmp.replace(folder/"results.jsonl")
        print(" / ".join(row[s]["status"] for s in manifest["protocol"]["stages"]),flush=True)
    if args.smoke:
        print("SMOKE CHECK ONLY. Four tasks cannot establish a ranking.")
    show(score.finish(folder,manifest,rows))


def main(argv=None):
    p = argparse.ArgumentParser(description="Local Engineering Benchmark · Python, C++, vision and graphics")
    commands = p.add_subparsers(dest="action",required=True)
    commands.add_parser("list",help="list task IDs and languages")
    commands.add_parser("prompt",help="print exactly the public contract").add_argument("id")
    models = commands.add_parser("models",help="query a local /v1/models endpoint")
    v = commands.add_parser("verify",help="run only trusted references and deliberately wrong controls")
    v.add_argument("--docker",action="store_true",help="run the controls in the worker image")
    v.add_argument("--out",type=Path,help="new control report JSON path")
    r = commands.add_parser("run",help="evaluate a chat model, always using Docker")
    for c in (models,r):
        c.add_argument("--base-url",default=os.getenv("LEB_BASE_URL","http://127.0.0.1:8080/v1"))
    for c in (r,v):
        c.add_argument("--seed",type=int,default=20261221,help="case and order seed")
        c.add_argument("--smoke",action="store_true",help="one task per category for connectivity checks")
    r.add_argument("--model",required=True)
    r.add_argument("--label")
    r.add_argument("--out",type=Path,required=True,help="fresh directory or a partial run with --resume")
    r.add_argument("--quant",default="unspecified",help="record the exact quantization")
    r.add_argument("--runtime",default="unspecified",help="record server version, chat template and thinking settings")
    r.add_argument("--hardware",default="unspecified",help="record GPU, offload, power and memory")
    r.add_argument("--context",type=int,default=0,help="record server context window, 0 if unknown")
    r.add_argument("--max-tokens",type=int,default=4096)
    r.add_argument("--temperature",type=float,default=0.0)
    r.add_argument("--repeats",type=int,default=1)
    r.add_argument("--timeout",type=int,default=300,help="seconds per generation")
    r.add_argument("--repair",action="store_true",help="always request one revision using only public feedback")
    r.add_argument("--resume",action="store_true",help="continue an interrupted run with identical settings")
    commands.add_parser("report",help="show a completed run").add_argument("folder",type=Path)
    c = commands.add_parser("compare",help="compare two completed runs under one protocol")
    c.add_argument("a",type=Path)
    c.add_argument("b",type=Path)
    c.add_argument("--stage",choices=["direct","revised"],default="direct")
    args = p.parse_args(argv)
    try:
        if args.action=="list":
            for t in suite():
                print(f"{t.id}  {t.domain:10s} {t.lang:4s}  {t.title}")
        elif args.action=="prompt":
            tasks = {t.id:t for t in suite()}
            if args.id not in tasks:
                raise ValueError("Unknown ID. See list.")
            print(tasks[args.id].prompt())
        elif args.action=="models":
            print(json.dumps(endpoint.call(args.base_url,"models",20),indent=2))
        elif args.action=="verify":
            verify(args)
        elif args.action=="run":
            run(args)
        elif args.action=="report":
            manifest,rows = score.load(args.folder)
            print(manifest["label"],manifest["protocol_id"])
            if manifest["protocol"]["smoke"]:
                print("SMOKE CHECK ONLY")
            show({s:score.summary(manifest,rows,s) for s in manifest["protocol"]["stages"]})
        elif args.action=="compare":
            a,b = score.load(args.a),score.load(args.b)
            if a[0]["protocol"]["smoke"] or b[0]["protocol"]["smoke"]:
                raise ValueError("Smoke checks cannot be ranked. Run the full suite.")
            print(json.dumps(score.paired(a,b,args.stage),indent=2))
    except (grader.InfrastructureError,ValueError,OSError,subprocess.SubprocessError) as e:
        p.exit(2,f"Stopped. {e}\n")


if __name__=="__main__":
    main()
