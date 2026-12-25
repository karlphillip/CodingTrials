"""Compile both the public policy and replay path in every control."""
from ..challenge import variant
from . import cpp_project


def build_pair(key, title, spec, records, oracle, header, policy, replay, alternative,
               policy_bug, state_bug, boundary_bug, starter):
    header += "\nRow probe(const Row&);\nRow replay(const Row&);\n"
    bad_policy = variant(policy, policy_bug)
    bad_state = variant(replay, state_bug)
    return cpp_project(key, title, spec, records, oracle, header, (policy, replay),
                       alternative, (bad_policy, starter), {
                           "policy": (bad_policy, replay), "state": (policy, bad_state),
                           "boundary": (policy, variant(replay, boundary_bug))})
