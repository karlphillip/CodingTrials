"""One editable module per task, with policy faults that preserve the examples."""

from .scale import Burst, faults


def scenario(
    title, skills, goal, spec, driver, stub, primary, alternate, size, *, sdk=None
):
    edit = "service.hpp" if sdk else "engine.py"
    main = "main.cpp" if sdk else "probe.py"
    locked = {main: driver}
    if sdk:
        locked["sdk.hpp"] = sdk
        header = '#pragma once\n#include "sdk.hpp"\n'
        stub, primary, alternate = (header + x for x in (stub, primary, alternate))
    return Burst(
        title,
        goal,
        skills,
        spec,
        locked,
        {edit: stub},
        {edit: primary},
        {edit: alternate},
        size,
        faults(edit, edit, edit),
    )
