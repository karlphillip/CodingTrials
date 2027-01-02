"""Local model discovery and optional, explicitly supplied Strata startup evidence."""

import json
import re

from bench.grader import InfrastructureError
from tools import operations as ops
from tools.operations import need


def startup(path):
    # Retain no log lines. Limit reads of long-lived files and ignore gateway defaults,
    # request text and counters. Scope observations to the latest recognizable startup.
    with path.open("rb") as f:
        f.seek(max(0, f.seek(0, 2) - 4*1024*1024))
        lines = f.read().decode("utf-8", errors="replace").splitlines()
    out = {}
    ready = False
    for line in lines:
        if line.startswith("[ncx] "):
            msg = line.partition("[ncx] ")[2]
            if msg.startswith(("vision encoder on ", "GGUF opened:", "PLAN:")):
                out, ready = {}, False
            if msg.startswith("READY:"):
                out, ready = {"engine": "nemochonk"}, True
            if not ready:
                continue
            draft = re.match(r"DMTP-5 loaded: (\d{1,5})/(\d{1,5}) experts .*?top_k=(\d{1,5}), rmode=(\d{1,5})", msg)
            if draft:
                loaded, total, top_k, mode = map(int, draft.groups())
                out["dmtp5"] = dict(loaded=loaded, total=total, expert_top_k=top_k, rmode=mode)
            spec = re.match(r"serve: speculative decode (on|off)\b", msg)
            if spec:
                out["speculative_decode"] = spec[1] == "on"
    return out if len(out) > 1 else None


def annotate(runtime, path):
    fields = startup(path)
    need(fields, "No supported engine READY evidence. Check the current engine log.")
    return runtime + " | startup evidence " + json.dumps(fields, sort_keys=True)


def advertised(args):
    try:
        listing = ops.discover(args)
    except InfrastructureError as e:
        if "401" in str(e):
            raise InfrastructureError("HTTP 401. Check the Desktop API gateway. Use authorized "
                                      "LEB_API_KEY only if required. No generation started.") from e
        raise
    need(isinstance(listing, dict) and isinstance(listing.get("data"), list), "Invalid model list")
    matches = [v for v in listing["data"] if isinstance(v, dict) and v.get("id") == args.model]
    need(len(matches) == 1, "The exact model must be advertised once")
    model = matches[0]
    state = model.get("status")
    if isinstance(state, dict):
        state = state.get("value")
    need(state is None or state in ("loaded", "ready"), "Model is not reported loaded or ready")
    lengths = {}
    for key in ("context_length", "n_ctx"):
        value = model.get(key)
        if value is None:
            continue
        need(type(value) is int or (isinstance(value, str) and value.isdecimal()),
             f"Invalid server context in {key}")
        lengths[key] = int(value)
    if any(v != args.context for v in lengths.values()):
        reported = ", ".join(f"{key}={value}" for key, value in lengths.items())
        raise ValueError(f"Server context differs from --context {args.context} ({reported}). "
                         "Reload the model with the configured context and retry.")
    return dict(model=args.model, state=state, reported_context=args.context if lengths else None)


def inspect(args):
    need(args.model and args.context > 0, "Provide --model and --context")
    fields = startup(args.engine_log) if args.engine_log else None
    return dict(**advertised(args), transport=ops.route(args.transport),
                startup_evidence=fields, generation_requests=0)
