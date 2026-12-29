"""Combine independent, verified receipts without creating or replacing a worker."""

import os
import subprocess
from types import SimpleNamespace

from bench.grader import InfrastructureError
from bench.tasks import fingerprint
from engineering import evaluate
from tools import operations as ops
from tools.operations import need

from .core import protocol as core
from . import scope
from .challenge import controls


def code_id(profile):
    if profile == "preview":
        return core.code_id()
    if profile == "complete":
        return fingerprint({name: code_id(name) for name in scope.COMPONENTS})
    return controls.code_id(profile)


def verify(image, profile):
    if profile == "preview":
        return core.verify(image)
    if profile != "complete":
        return controls.verify(image, profile)
    entries = {}
    for name in scope.COMPONENTS:
        for record in verify(image, name):
            key = record["id"]
            need(entries.setdefault(key, record) == record, "Conflicting receipts for " + key)
    need(entries.keys() == scope.metadata().keys(), "Controls do not cover the complete catalog")
    return list(entries.values())


def setup(jobs, profile):
    scope.projects("all", profile=profile)
    for name in scope.COMPONENTS if profile == "complete" else [profile]:
        if name == "preview":
            core.setup(jobs=jobs)
        else:
            controls.setup(jobs, name)
    if profile == "complete":
        print(f"{len(verify(evaluate.image_id(), profile))} distinct projects verified.")


def doctor(strict, profile):
    if profile == "preview":
        from .core.cli import doctor as original
        return original(strict)
    if profile != "complete":
        return controls.doctor(strict, profile)
    state = dict(pack=profile, worker=evaluate.IMAGE, verified_controls=0, issues=[])
    try:
        scope.projects("all", profile=profile)
        ops.linux_engine()
        state["image"] = evaluate.image_id()
        state["verified_controls"] = len(verify(state["image"], profile))
        state["transport"] = ops.route(os.getenv("LEB_TRANSPORT") or "auto")
        ops.ready_transport(SimpleNamespace(windows=state["transport"] == "windows"))
    except (OSError, ValueError, TypeError, KeyError, InfrastructureError, subprocess.SubprocessError) as e:
        state["issues"].append(str(e))
    state["ready"] = not state["issues"]
    ops.emit(state)
    return int(strict and not state["ready"])
