"""Non-scoring observations derived from verified evidence. No answer text is exported."""
from collections import Counter, defaultdict
from contextlib import contextmanager
import hashlib
import math
import threading

from engineering import transport
from engineering.tasks import parse_submission

from . import seeds
from .core.results import read
from .calibration import BUDGET

FIELDS = ("seed", "temperature", "top_p", "min_p", "top_k", "repeat_penalty")
CONTROLLER = threading.Lock()


def reported(data):
    """Only copy numeric fields from explicit generation metadata, never arbitrary extras."""
    if not isinstance(data, dict):
        return {}
    result = {}
    if type(data.get("seed")) is int and abs(data["seed"]) <= 2**64:
        result["seed"] = data["seed"]
    for key in ("sampling", "generation_settings", "effective_sampling"):
        group = data.get(key)
        if isinstance(group, dict):
            for field in FIELDS:
                value = group.get(field)
                if type(value) in (float, int) and abs(value) <= 2**64 and math.isfinite(value):
                    if field not in ("seed", "top_k") or type(value) is int:
                        result[field] = value
    return result


@contextmanager
def observe(manifest, project, repeat):
    """Apply the protocol at the frozen synchronous selector's transport boundary.

    Only the owning controller thread can annotate a reply. Clear observations on
    every call (including deadlines) and restore the frozen entry points on exit.
    """
    with CONTROLLER:
        owner = threading.get_ident()
        request, sample = transport.request, transport.sample
        current = {}
        drafts = {}
        active = None

        def receive(url, windows, path, timeout, body=None):
            captured = (threading.get_ident() == owner and active is not None
                        and path == "chat/completions")
            if captured and body["messages"] != active[0]:
                raise ValueError("Unexpected generation request")
            if captured and active[1] is not None:
                body = dict(body, seed=active[1])
            data = request(url, windows, path, timeout, body)
            if captured:
                current.update(reported(data))
                if isinstance(data, dict):
                    drafts.update(draft_counts(data.get("timings")))
            return data

        def annotate(m, messages):
            if threading.get_ident() != owner or m is not manifest:
                return sample(m, messages)
            nonlocal active
            # Infer the leg from the frozen selector's conversation, not call
            # count. A resumed trial can begin with just the repair request.
            stage = {1: "direct", 3: "repair"}[len(messages)]
            seed = seeds.requested(manifest["protocol"], project, repeat, stage)
            current.clear()
            drafts.clear()
            active = (messages, seed)
            try:
                reply = sample(m, messages)
            finally:
                active = None
            if seed is not None:
                reply = dict(reply, requested_seed=seed)
            if drafts:
                reply = dict(reply, draft_counts=drafts.copy())
            return dict(reply, reported_sampling=current.copy()) if current else reply

        try:
            transport.request, transport.sample = receive, annotate
            yield
        finally:
            transport.request, transport.sample = request, sample


def rate(value, divisor):
    return round(value / divisor, 4) if value is not None and divisor else None


def equality(before, after):
    return None if before is None or after is None else before == after


def repeat_stats(values):
    observed = [v for v in values if v is not None]
    unique = len(set(observed))
    covered = len(observed) == len(values) and len(values) >= 2
    return dict(requests=len(values), observed=len(observed), distinct=unique,
                duplicates=len(observed)-unique, all_identical=(unique == 1 if covered else None))


def enrich(run, manifest, rows, folder):
    p = manifest["protocol"]
    editable = {t["id"]: t["editable"] for t in p["tasks"]}
    groups = {key: {"direct": [], "repair": [], "selected": []} for key in editable}
    metadata = defaultdict(list)
    for row, trial in zip(rows, run["trials"], strict=True):
        project = row["id"]
        texts, sources, settings = {}, {}, {}
        for stage, call in row["requests"].items():
            file = folder / "answers" / f"{project}-{row['trial']}-{stage}.json"
            reply = read(file)["reply"]
            text = reply["content"]
            texts[stage] = hashlib.sha256(text.encode()).digest() if text.strip() else None
            sources[stage] = None if reply["failure"] else parse_submission(editable[project], text)
            groups[project][stage].append(texts[stage])
            fields = reported({"sampling": call.get("reported_sampling")})
            settings[stage] = fields or None
            for key, value in fields.items():
                metadata[key].append(value)
        groups[project]["selected"].append(texts[row["selected"]])
        trial.update(sampling=settings, repair_status=row["development"].get("repair", {}).get("status"),
                     same_reply=equality(texts["direct"], texts.get("repair")),
                     same_source=equality(sources["direct"], sources.get("repair")))
    by_project = {key: {stage: repeat_stats(group) for stage, group in stages.items()}
                  for key, stages in groups.items()}
    run["repetition"] = dict(projects=by_project)
    for stage in ("direct", "repair", "selected"):
        measured = [v[stage]["all_identical"] for v in by_project.values()]
        run["repetition"][stage] = dict(identical=measured.count(True),
                                        comparable=len(measured)-measured.count(None))
    for key in ("same_reply", "same_source"):
        for subset, selected in (("attempted", False), ("accepted", True)):
            values = [t[key] for t in run["trials"] if t["attempted"]
                      and (not selected or t["selected"] == "repair")]
            count = len(values)-values.count(None)
            same = values.count(True)
            run["repairs"][key+"_"+subset] = dict(identical=same, comparable=count,
                                                  unknown=len(values)-count, rate=rate(same, count))
    run["sampling"] = dict(
        case_seed=p["case_seed"], requested=dict(temperature=p["temperature"],
                                                 max_tokens=p["max_tokens"], seed=None),
        provider={k: dict(coverage=len(metadata[k]), distinct=len(set(metadata[k])),
                          constant=metadata[k][0] if len(set(metadata[k])) == 1 else None)
                  for k in FIELDS})
    if "generation_seeds" in p:
        seed_diagnostics(run, p, rows)
    run["efficiency"] = dict(completion_tokens_per_request_second=rate(run["completion_tokens"], run["request_s"]),
                             active_seconds_per_assisted_solve=rate(run["active_s"], run["assisted"]["solved"]),
                             completion_tokens_per_assisted_solve=rate(run["completion_tokens"], run["assisted"]["solved"]))
    for stage in ("direct", "assisted"):
        summary = run[stage]
        counts = Counter(summary["status_counts"])
        budget = sum(counts[k] for k in BUDGET)
        summary.update(budget_misses=budget, wrong_answers=counts["wrong_answer"],
                       other_failures=summary["attempts"]-summary["solved"]-budget-counts["wrong_answer"])
    run["repairs"]["budget_misses"] = sum(t["repair_status"] in BUDGET for t in run["trials"])


def draft_counts(timings):
    """Recognize only complete pairs of numeric counters. Missing differs from zero."""
    if isinstance(timings, dict):
        for offered, accepted in (("drafts_offered", "drafts_accepted"), ("draft_n", "draft_n_accepted")):
            n, k = timings.get(offered), timings.get(accepted)
            if type(n) is int and type(k) is int and 0 <= k <= n <= 2**53:
                return dict(offered=n, accepted=k)
    return {}


def request_details(run, rows):
    counts = []
    failures = Counter()
    for trial, row in zip(run["trials"], rows, strict=True):
        trial["calls"] = {}
        for stage, call in row["requests"].items():
            failures[call["failure"]] += 1
            pair = call.get("draft_counts")
            if pair:
                counts.append(pair)
            trial["calls"][stage] = dict(completion_tokens=call.get("completion_tokens"),
                                         finish_reason=call.get("finish_reason"),
                                         seconds=call["generation_s"])
    run["truncations"] = failures["truncated"]
    run["generation_timeouts"] = failures["generation_timeout"]
    offered = sum(v["offered"] for v in counts) if counts else None
    accepted = sum(v["accepted"] for v in counts) if counts else None
    run["drafting"] = dict(coverage=len(counts), offered=offered, accepted=accepted,
                           acceptance=rate(accepted, offered))


def seed_diagnostics(run, protocol, rows):
    """Report support separately from response diversity. An echo is not proof."""
    policy = protocol["generation_seeds"]
    sampling = run["sampling"]
    sampling["generation_seeds"] = policy
    sampling["requested"]["seed"] = policy["mode"]
    counts = Counter()
    for row, trial in zip(rows, run["trials"], strict=True):
        trial["requested_seeds"] = {}
        for stage, call in row["requests"].items():
            seed = call.get("requested_seed")
            trial["requested_seeds"][stage] = seed
            observed = (trial["sampling"][stage] or {}).get("seed")
            if seed is None:
                counts["omitted"] += 1
            elif observed is None:
                counts["unreported"] += 1
            else:
                counts["matched" if observed == seed else "mismatched"] += 1
    sampling["seed_check"] = {key: counts[key] for key in
                              ("matched", "mismatched", "unreported", "omitted")}
    warnings = []
    if counts["mismatched"]:
        warnings.append(f'{counts["mismatched"]} reported seeds differ from the request.')
    if counts["unreported"]:
        warnings.append(f'{counts["unreported"]} requested seeds were not reported by the provider.')
    for stage in ("direct", "repair"):
        same = run["repetition"][stage]["identical"]
        if same:
            warnings.append(f"{same} projects returned identical {stage} replies across repeats. "
                            "Repeated text can limit evidence of diversity.")
    sampling["warnings"] = warnings
