"""Portable generation schedule, independent of case generation and execution order."""

from hashlib import sha256

from bench.tasks import fingerprint
from tools.operations import need


def value(project, repeat, stage):
    """Use positive signed 31-bit values supported by local serving backends."""
    need(stage in ("direct", "repair") and type(repeat) is int and repeat > 0,
         "Invalid generation position")
    key = f"CodingTrials/generation/1/{project}/{repeat}/{stage}"
    return 1 + int.from_bytes(sha256(key.encode("utf-8")).digest()[:8], "big") % 2147483647


def policy(schedule, mode):
    need(mode in ("distinct", "omitted"), "Unknown seed policy")
    if mode == "omitted":
        return {"mode": mode}
    # Include potential repairs even when a particular model needs none.
    values = [value(project, repeat, stage)
              for project, repeat in schedule for stage in ("direct", "repair")]
    need(len(set(values)) == len(values), "Generation seed collision")
    return dict(mode=mode, algorithm="sha256-31-v1", schedule_digest=fingerprint(values))


def requested(protocol, project, repeat, stage):
    if protocol.get("generation_seeds", {}).get("mode") == "distinct":
        return value(project, repeat, stage)
    return None


def verify(protocol, project, repeat, stage, request):
    expected = requested(protocol, project, repeat, stage)
    if expected is None:
        need("requested_seed" not in request, "Unexpected generation seed")
    else:
        actual = request.get("requested_seed")
        need(type(actual) is int and actual == expected, "Wrong requested generation seed")
