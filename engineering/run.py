"""Two-stage policy. Development choices are durable before blind grading."""

import json
import platform
import random
import time
from datetime import datetime, timezone

from bench.score import write_json
from bench.tasks import fingerprint

from . import evaluate, transport


def utc():
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds")


def schedule(manifest):
    p = manifest["protocol"]
    order = []
    for n in range(1, p["repeats"] + 1):
        ids = [t["id"] for t in p["tasks"]]
        random.Random(f"{p['case_seed']}:{n}").shuffle(ids)
        order.extend((k, n) for k in ids)
    return order


def manifest_for(args, info, image):
    p = dict(
        version=evaluate.VERSION,
        code=evaluate.code_id(),
        image=image,
        track=args.track,
        case_seed=args.seed,
        smoke=args.smoke,
        stages=["direct", "assisted"],
        repair="off" if args.direct_only else "on_development_failure",
        temperature=float(args.temperature),
        max_tokens=args.max_tokens,
        timeout_s=args.timeout,
        repeats=args.repeats,
        context=args.context,
        windows=args.windows,
        tasks=info,
        python=platform.python_version(),
    )
    return dict(
        label=args.label or args.model,
        model=args.model,
        protocol=p,
        protocol_id=fingerprint(p),
        runtime=args.runtime,
        hardware=args.hardware,
        quantization=args.quant,
        base_url=args.base_url,
        host=platform.platform(),
    )


def read_record(path, identity):
    data = json.loads(path.read_text())
    digest = data.pop("digest")
    if fingerprint(data) != digest or data["identity"] != identity:
        raise ValueError("Record changed: " + path.name)
    return data


def save_record(path, data):
    if path.exists():
        if read_record(path, data["identity"]) != data:
            raise ValueError("Existing record disagrees: " + path.name)
    else:
        write_json(path, dict(data, digest=fingerprint(data)))
    return data


def select(t, trial, m, folder, runner, cost):
    key = f"{t.id}-{trial}"
    messages = [dict(role="user", content=t.prompt())]
    answers = {}
    artifacts = {}
    for stage in ("direct", "repair"):
        path = folder / "answers" / f"{key}-{stage}.json"
        identity = fingerprint([m, key, stage, messages])
        if path.exists():
            reply = read_record(path, identity)["reply"]
        else:
            reply = transport.sample(m, messages)
            cost["request_s"] += reply["generation_s"]
            cost["requests"] += 1
        data = dict(identity=identity, messages=list(messages), reply=reply)
        save_record(path, data)
        artifacts[str(path.relative_to(folder))] = fingerprint(data)
        files = t.parse(reply["content"]) if not reply["failure"] else None
        check = folder / "development" / f"{key}-{stage}.json"
        record_id = fingerprint([identity, reply])
        if check.exists():
            dev = read_record(check, record_id)
        else:
            dev = save_record(
                check,
                dict(
                    identity=record_id,
                    result=evaluate.batch(t, files, runner, "development", reply["failure"]),
                ),
            )
        artifacts[str(check.relative_to(folder))] = fingerprint(dev)
        answers[stage] = (files, reply, dev["result"])
        if (
            stage == "repair"
            or m["protocol"]["repair"] == "off"
            or dev["result"]["status"] == "pass"
        ):
            break
        prior = reply["content"] if files else "[No complete, correctly formatted source returned.]"
        messages.extend(
            [
                dict(role="assistant", content=prior),
                dict(role="user", content=evaluate.feedback(t.editable, dev["result"])),
            ]
        )
    chosen = (
        "repair" if "repair" in answers and answers["repair"][2]["status"] == "pass" else "direct"
    )
    commit = folder / "decisions" / f"{key}.json"
    decision = dict(
        identity=fingerprint([m, key]),
        artifacts=artifacts,
        chosen=chosen,
        source_digest=fingerprint(answers[chosen][0]),
    )
    save_record(commit, decision)
    if not t.task:
        patch = folder / "patches" / f"{key}.diff"
        diff = t.change(answers[chosen][0])
        if patch.exists() and patch.read_text() != diff:
            raise ValueError("Changed diff")
        patch.write_text(diff, encoding="utf8")
    return answers, decision


def trial(t, n, m, folder, runner, cost):
    answers, decision = select(t, n, m, folder, runner, cost)

    # No held-out job can be sent before select() returns a persisted decision.
    def grade(which):
        files, reply, dev = answers[which]
        hidden = evaluate.batch(t, files, runner, "hidden", reply["failure"])
        failed = dev["failed"] + hidden["failed"]
        status = dev["status"] if dev["status"] != "pass" else hidden["status"]
        return dict(
            status=status,
            passed=len(t.cases) - len(failed),
            total=len(t.cases),
            failed_cases=failed,
            solved=not failed,
            public_passed=t.dev - len(dev["failed"]),
            hidden=hidden,
            source_digest=fingerprint(files),
        )

    direct = grade("direct")
    final = grade("repair") if decision["chosen"] == "repair" else direct.copy()
    requests = {
        k: {k2: v for k2, v in reply.items() if k2 != "content"}
        for k, (_, reply, _) in answers.items()
    }
    for result, stages in [(direct, ["direct"]), (final, list(answers))]:
        for field in ("generation_s", "completion_tokens", "prompt_tokens"):
            result[field] = (
                sum(requests[s][field] for s in stages)
                if all(field in requests[s] for s in stages)
                else None
            )
    return dict(
        id=t.id,
        trial=n,
        direct=direct,
        assisted=final,
        requests=requests,
        development={k: dev for k, (_, _, dev) in answers.items()},
        selected=decision["chosen"],
        decision_digest=fingerprint(decision),
        decision=decision,
    )


def save_rows(folder, rows):
    tmp = folder / "results.tmp"
    tmp.write_text("".join(json.dumps(r, allow_nan=False) + "\n" for r in rows))
    tmp.replace(folder / "results.jsonl")


def execute(m, folder, tasks, resume, runner):
    from . import reporting

    if resume:
        if (folder / "complete.json").exists():
            raise ValueError("Already complete. Use report.")
        if json.loads((folder / "manifest.json").read_text()) != m:
            raise ValueError("Resume configuration differs")
        rows = [json.loads(line) for line in (folder / "results.jsonl").read_text().splitlines()]
        reporting.evidence(folder, m, rows)
        for key, recovered in reporting.read_sessions(folder).items():
            if recovered["state"] == "active":
                ends = [r["clock"]["end_s"] for r in rows if r["clock"]["session"] == key]
                recovered.update(state="interrupted", active_s=max([recovered["active_s"], *ends]))
                write_json(folder / "sessions" / f"{key}.json", recovered)
    else:
        folder.mkdir(parents=True, exist_ok=False)
        for sub in ("answers", "development", "decisions", "patches", "sessions"):
            (folder / sub).mkdir()
        write_json(folder / "manifest.json", m)
        rows = []
        save_rows(folder, rows)
    order = schedule(m)
    if [(r["id"], r["trial"]) for r in rows] != order[: len(rows)]:
        raise ValueError("Wrong saved task order")
    start = time.monotonic()
    path = folder / "sessions" / f"{len(list((folder / 'sessions').glob('*.json'))) + 1:03d}.json"
    session = dict(started_utc=utc(), resumed=bool(resume), initial_rows=len(rows), state="active")

    def stamp(state):
        write_json(
            path,
            dict(
                session,
                state=state,
                at_utc=utc(),
                rows=len(rows),
                active_s=round(time.monotonic() - start, 6),
            ),
        )

    stamp("active")
    try:
        lookup = {t.id: t for t in tasks}
        for key, n in order[len(rows) :]:
            a = time.monotonic()
            print(f"[{len(rows) + 1}/{len(order)}] {key} trial {n}", end=" ", flush=True)
            cost = dict(requests=0, request_s=0.0)
            row = trial(lookup[key], n, m, folder, runner, cost)
            row["clock"] = dict(
                session=path.stem,
                start_s=round(a - start, 6),
                end_s=round(time.monotonic() - start, 6),
                fresh_calls=cost["requests"],
                fresh_generation_s=round(cost["request_s"], 6),
            )
            row["row_digest"] = fingerprint(row)
            rows.append(row)
            save_rows(folder, rows)
            stamp("active")
            print(
                f"{row['direct']['status']} -> {row['assisted']['status']} ({row['selected']})",
                flush=True,
            )
        if evaluate.code_id() != m["protocol"]["code"]:
            raise ValueError("Source changed during run")
        stamp("finished")
    except BaseException:
        stamp("interrupted")
        raise
    return reporting.finish(folder, m, rows)
