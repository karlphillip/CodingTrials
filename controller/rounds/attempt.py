"""Only the latest answer and public development feedback enter a repair prompt."""
import time

from bench import endpoint
from bench.grader import InfrastructureError
from bench.tasks import fingerprint
from engineering import evaluate, transport
from tools.operations import need

from .. import diagnostics, seeds
from .protocol import SECONDS, TOKENS


def body(task, model, prior):
    messages = [dict(role="user", content=task.prompt())]
    n = len(prior)
    if n:
        last = prior[-1]
        dev = last["development"]
        # No private case, count, grade, exception or expected value reaches the model.
        advice = (evaluate.feedback(task.editable, dev) if dev["status"] != "pass" else
                  "Review your solution against the specification, including edge cases. "
                  "Return a complete replacement in the original format. No commentary.")
        messages += [dict(role="assistant", content=last["reply"]["content"] or "[No response]"),
                     dict(role="user", content=advice)]
    data = dict(model=model, messages=messages, temperature=0.2, stream=False,
                seed=seeds.value(task.id, n or 1, "repair" if n else "direct"))
    if not n:
        data["max_tokens"] = TOKENS
    return data


def sample(m, data, remaining):
    started = time.monotonic()
    try:
        result = transport.request(m["base_url"], m["protocol"]["windows"],
                                   "chat/completions", remaining, data)
    except endpoint.Deadline:
        return dict(content="", failure="generation_timeout", generation_s=time.monotonic()-started)
    elapsed = time.monotonic() - started
    if elapsed >= remaining:
        return dict(content="", failure="generation_timeout", generation_s=elapsed)
    try:
        choice = result["choices"][0]
        stop = choice.get("finish_reason")
        content = choice["message"]["content"]
        if content is None and stop == "length":
            content = ""
        if stop not in (None, "stop", "length") or not isinstance(content, str):
            raise ValueError()
        content.encode("utf8")
        if result.get("model") not in (None, "", m["model"]):
            raise InfrastructureError("Endpoint returned another model")
        usage = result.get("usage") or {}
        counts = {k: usage[k] for k in ("prompt_tokens", "completion_tokens")
                  if type(usage.get(k)) is int and usage[k] >= 0}
        if "max_tokens" in data and counts.get("completion_tokens", 0) > data["max_tokens"]:
            raise InfrastructureError("Provider exceeded the requested generation budget")
        return dict(content=content, finish_reason=stop, generation_s=elapsed,
                    failure="truncated" if stop == "length" else None,
                    provider=diagnostics.reported(result),
                    draft=diagnostics.draft_counts(result.get("timings")), **counts)
    except (ValueError, KeyError, TypeError, IndexError, AttributeError) as exc:
        raise InfrastructureError("Invalid completion payload") from exc


def grade(task, row, image):
    reply = row["reply"]
    files = None if reply["failure"] else task.parse(reply["content"])

    public_lines = {}

    def docker(job):
        result = evaluate.docker(job, image)
        if hasattr(task, "explain") and result["status"] == "ok":
            public_lines[job["mode"]] = result["stdout"].splitlines()
        return result

    dev = evaluate.batch(task, files, docker, "development", reply["failure"])
    if hasattr(task, "explain"):
        task.explain(dev["builds"], public_lines)
    row["development"] = dev
    if not dev["failed"]:
        row["hidden"] = evaluate.batch(task, files, lambda job: evaluate.docker(job, image), "hidden")
    row["status"] = row.get("hidden", dev)["status"]


def verify(task, model, prior, row):
    from ..core.results import check_batch
    data = body(task, model, prior)
    reply = row["reply"]
    need(row["request_digest"] == fingerprint(data) and row["seed"] == data["seed"],
         "Changed request or seed")
    need(0 <= reply["generation_s"] and 0 < row["timeout_s"] <= SECONDS,
         "Invalid request duration")
    need(reply["failure"] in (None, "generation_timeout", "truncated") and
         isinstance(reply["content"], str), "Invalid response")
    if not prior:
        need(reply.get("completion_tokens", 0) <= TOKENS, "Round one budget exceeded")
    if reply["failure"] != "generation_timeout":
        need(reply["generation_s"] < row["timeout_s"] and
             (reply["failure"] == "truncated") == (reply["finish_reason"] == "length"),
             "Late or inconsistent response")
    if "status" not in row:
        return
    need(row["grade_s"] >= 0, "Invalid grading duration")
    dev = row["development"]
    check_batch(task, dev, range(task.dev))
    need(bool(dev["failed"]) == ("hidden" not in row), "Wrong grading order")
    if reply["failure"]:
        need(dev["status"] == reply["failure"], "Changed generation failure")
    if "hidden" in row:
        check_batch(task, row["hidden"], range(task.dev, len(task.cases)))
    need(row["status"] == row.get("hidden", dev)["status"], "Changed outcome")
