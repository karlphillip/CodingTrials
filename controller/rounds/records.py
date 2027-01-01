"""One atomic, manifest-bound checkpoint per task, including partially graded replies."""
from bench.score import write_json
from bench.tasks import fingerprint
from tools.operations import need

from .. import scope
from ..core.results import read, rows_from
from . import attempt


def persist(folder, project):
    path = folder / "answers" / (project["id"]+".json")
    write_json(path, dict(project=project, digest=fingerprint(project)))


def validate(task, model, item, settings):
    deadline = settings["round2"]["deadline_s"]
    calls = item["attempts"]
    need(item["id"] == task.id and calls, "Wrong task record")
    previous = 0
    for i, call in enumerate(calls):
        if i:
            need(calls[i-1]["status"] != "pass" and
                 (i == 1 or calls[i-1]["status"] != "generation_timeout"),
                 "Unexpected extra model request")
            need("repair_started" in item and call["offset_s"] >= previous,
                 "Invalid timed-round offset")
            previous = call["offset_s"] + call["reply"]["generation_s"] + call.get("grade_s", 0)
        else:
            need(call["offset_s"] == 0, "Invalid opening request")
        limit = deadline if i else settings["round1"]["timeout_s"]
        need(call["timeout_s"] == limit - call["offset_s"], "Changed deadline")
        attempt.verify(task, model, calls[:i], call)
    if "round1_s" in item:
        need(item["round1_s"] == calls[0]["reply"]["generation_s"] + calls[0]["grade_s"],
             "Inconsistent round 1 time")
    if "repair_started" in item:
        need(calls[0]["status"] != "pass" and item["round1_s"] >= calls[0]["reply"]["generation_s"],
             "Ineligible second round")
    if item["complete"]:
        first = calls[0]
        need(item["round1_s"] >= first["reply"]["generation_s"] and
             ("repair_started" in item) == (first["status"] != "pass"), "Missing round")
        if first["status"] == "pass":
            need(item["round2_s"] is None, "Successful first round must skip round two")
        else:
            need(item["round2_s"]+1e-6 >= previous and
                 (item["round2_s"] >= deadline or
                  len(calls) > 1 and calls[-1]["status"] in ("pass", "generation_timeout")),
                 "Timed round stopped early")


def checkpoints(folder, m, *, complete=False):
    p = m["protocol"]
    tasks = {t.id: t for t in scope.projects(p["domain"], p["smoke"], p["pack"])}
    found = {f.stem for f in (folder / "answers").glob("*.json")}
    need(found == {key for key, _ in p["schedule"][:len(found)]}, "Wrong checkpoint order")
    out = []
    binding = fingerprint(m)
    for key, _ in p["schedule"][:len(found)]:
        path = folder / "answers" / (key+".json")
        need(not path.is_symlink(), "Invalid checkpoint")
        record = read(path)
        item = record["project"]
        need(fingerprint(item) == record["digest"] and item["manifest"] == binding,
             "Changed checkpoint evidence")
        validate(tasks[key], m["model"], item, p)
        out.append(item)
        need(item["complete"] or not complete and len(out) == len(found), "Unfinished project")
    need(not complete or len(out) == len(tasks), "Incomplete run")
    if not complete and (folder/"results.jsonl").exists():
        rows = rows_from(folder)
        expected = [public(t) for t in out if t["complete"]]
        # A crash can land between the atomic project and index writes.
        need(0 <= len(expected)-len(rows) <= 1 and fingerprint(rows) == fingerprint(expected[:len(rows)]),
             "Changed checkpoint index")
    return out


def public(item):
    calls = item["attempts"]
    first = calls[0]
    requests = {}
    for i, call in enumerate(calls):
        reply = call["reply"]
        requests[str(i+1)] = dict(
            round=1 if i == 0 else 2, status=call["status"], seed=call["seed"],
            grade_s=call["grade_s"], offset_s=call["offset_s"], timeout_s=call["timeout_s"],
            **{key: reply[key] for key in ("generation_s", "completion_tokens", "prompt_tokens",
                                         "provider", "draft", "finish_reason") if key in reply})
    timed = "repair_started" in item
    final = calls[-1]["status"]
    if timed and final != "pass":
        final = "deadline"
    return dict(id=item["id"], trial=1, requests=requests,
                round1_s=item["round1_s"], round2_s=item["round2_s"],
                round1_model_s=first["reply"]["generation_s"],
                round2_model_s=sum(c["reply"]["generation_s"] for c in calls[1:]) if timed else None,
                direct=dict(status=first["status"], solved=first["status"] == "pass"),
                assisted=dict(status=final, solved=final == "pass"))
