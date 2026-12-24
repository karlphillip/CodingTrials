"""One vote per task. Resample paired task IDs within the four domains."""
from collections import Counter
import csv
import json
import math
from pathlib import Path
import random
from statistics import mean, median
from .tasks import DOMAINS, fingerprint


def validate(manifest,rows):
    protocol = manifest["protocol"]
    if manifest["protocol_id"]!=fingerprint(protocol):
        raise ValueError("Invalid protocol digest")
    tasks = {d["id"]:d for d in protocol["tasks"]}
    expected = {(i,r) for i in tasks for r in range(1,protocol["repeats"]+1)}
    keys = [(s["id"],s["trial"]) for s in rows]
    if len(keys)!=len(expected) or set(keys)!=expected:
        raise ValueError("Incomplete, duplicated or unexpected task/trial")
    for s in rows:
        meta = tasks[s["id"]]
        for stage in protocol["stages"]:
            g = s[stage]
            if g["status"] not in ("pass","wrong_answer","bad_output","build_error","run_error",
                                     "build_timeout","run_timeout","format_error","output_limit",
                                     "generation_timeout","truncated"):
                raise ValueError("Unknown infrastructure status")
            if (g["total"]!=meta["count"] or not 0<=g["passed"]<=g["total"] or
                g["solved"]!=(g["status"]=="pass") or g["solved"]!=(g["passed"]==g["total"])):
                raise ValueError("Inconsistent trial")
    if set(x["domain"] for x in tasks.values())!=set(DOMAINS):
        raise ValueError("Missing domain")


def percent(x):
    return round(100*x,4)


def by_task(manifest,rows,stage):
    stats = {}
    for task in manifest["protocol"]["tasks"]:
        v = [r[stage] for r in rows if r["id"]==task["id"]]
        n = len(v)
        c = sum(g["solved"] for g in v)
        stats[task["id"]] = dict(**task,solved=c,attempts=n,rate=c/n,
                                 case_rate=mean(g["passed"]/g["total"] for g in v),
                                 always_solved=int(n==c),
                                 at3=(1-math.comb(n-c,3)/math.comb(n,3) if n>=3 else None))
    return stats


def macro(stats,field="rate"):
    return mean(mean(v[field] for v in stats.values() if v["domain"]==d) for d in DOMAINS)


def summary(manifest,rows,stage):
    validate(manifest,rows)
    stats = by_task(manifest,rows,stage)
    def group(group_by,value):
        vals = [v for v in stats.values() if v[group_by]==value]
        return dict(tasks=len(vals),solved=sum(x["solved"] for x in vals),
                    attempts=sum(x["attempts"] for x in vals),score=percent(mean(x["rate"] for x in vals)))
    grades = [r[stage] for r in rows]
    times = [r["direct"]["generation_s"] + (r["revised"]["generation_s"] if stage=="revised" else 0)
             for r in rows if "generation_s" in r["direct"]]
    all_tokens = [r[s].get("completion_tokens") for r in rows for s in
                  (["direct","revised"] if stage=="revised" else ["direct"])]
    return dict(score=percent(macro(stats)), tasks=len(stats),solved=sum(g["solved"] for g in grades),
                attempts=len(rows), always_solved=percent(macro(stats,"always_solved")),
                pass_at_3=percent(macro(stats,"at3")) if manifest["protocol"]["repeats"]>=3 else None,
                case_score=percent(macro(stats,"case_rate")),
                domains={d:group("domain",d) for d in DOMAINS},
                languages={s:group("lang",s) for s in ("py","cpp")},
                status_counts=dict(Counter(g["status"] for g in grades)),
                generation_total_s=round(sum(times),3) if times else None,
                generation_median_s=round(median(times),3) if times else None,
                generation_p95_s=round(sorted(times)[math.ceil(.95*len(times))-1],3) if times else None,
                completion_tokens=sum(all_tokens) if all(type(t)==int for t in all_tokens) else None,
                per_task=stats)


def paired(a,b,stage,draws=5000):
    ma,ra = a
    mb,rb = b
    for m,rs in (a,b):
        validate(m,rs)
    if ma["protocol_id"]!=mb["protocol_id"]:
        raise ValueError("Different protocols. Match the suite, worker, inputs, sampling and budgets.")
    if stage not in ma["protocol"]["stages"]:
        raise ValueError("Requested stage not present")
    x,y = by_task(ma,ra,stage),by_task(mb,rb,stage)
    deltas = {k:y[k]["rate"]-v["rate"] for k,v in x.items()}
    blocks = [[deltas[k] for k,v in x.items() if v["domain"]==d] for d in DOMAINS]
    rng = random.Random(119)
    sample = sorted(sum(sum(rng.choices(values,k=len(values)))/len(values) for values in blocks)/4
                    for _ in range(draws))
    out = dict(A=ma["label"],B=mb["label"],stage=stage,
               A_score=percent(macro(x)),B_score=percent(macro(y)),
               delta_B_minus_A_pp=percent(macro(y)-macro(x)),
               domain_delta_pp={d:percent(mean(block)) for d,block in zip(DOMAINS,blocks)},
               tasks_B_higher=[k for k,v in deltas.items() if v>0],
               tasks_A_higher=[k for k,v in deltas.items() if v<0],
               tasks_tied=sum(v==0 for v in deltas.values()),
               bootstrap95_pp=([percent(sample[int(.025*draws)]),percent(sample[int(.975*draws)-1])]
                               if min(map(len,blocks))>1 else None),
               caution="Exploratory paired task bootstrap. Small curated suite. No population claim.")
    if ma["protocol"]["repeats"]==1:
        wins = len(out["tasks_B_higher"])
        losses = len(out["tasks_A_higher"])
        n = wins+losses
        out["exact_two_sided_mcnemar_p"] = min(1.,2*sum(math.comb(n,i) for i in range(min(wins,losses)+1))/2**n)
    for label,m,rs in (("A",ma,ra),("B",mb,rb)):
        s = summary(m,rs,stage)
        out[label+"_generation_s"] = s["generation_total_s"]
    return out


def write_json(path,obj):
    tmp = path.with_suffix(path.suffix+".tmp")
    tmp.write_text(json.dumps(obj,indent=2,allow_nan=False)+"\n",encoding="utf-8")
    tmp.replace(path)


def finish(folder,manifest,rows):
    validate(manifest,rows)
    stages = manifest["protocol"]["stages"]
    stats = {s:summary(manifest,rows,s) for s in stages}
    if "revised" in stages:
        stats["revised"]["fixed"] = sum(not r["direct"]["solved"] and r["revised"]["solved"] for r in rows)
        stats["revised"]["regressed"] = sum(r["direct"]["solved"] and not r["revised"]["solved"] for r in rows)
    write_json(folder/"scores.json",stats)
    with (folder/"trials.csv").open("w",newline="",encoding="utf8") as f:
        writer = csv.writer(f)
        fields = ["status","passed","total","public_passed","build_s","run_s","generation_s",
                  "prompt_tokens","completion_tokens","max_abs_error","wrong_values","compared_values"]
        writer.writerow(["task","domain","language","trial","stage"]+fields)
        for r in rows:
            task = stats["direct"]["per_task"][r["id"]]
            for s in stages:
                writer.writerow([r["id"],task["domain"],task["lang"],r["trial"],s]+[r[s].get(k) for k in fields])
    write_json(folder/"complete.json",dict(protocol_id=manifest["protocol_id"],record_digest=fingerprint([manifest,rows])))
    return stats


def load(folder):
    folder = Path(folder)
    manifest = json.loads((folder/"manifest.json").read_text())
    rows = [json.loads(l) for l in (folder/"results.jsonl").read_text().splitlines()]
    receipt = json.loads((folder/"complete.json").read_text())
    if receipt["record_digest"]!=fingerprint([manifest,rows]):
        raise ValueError("Records changed since completion")
    validate(manifest,rows)
    return manifest,rows
