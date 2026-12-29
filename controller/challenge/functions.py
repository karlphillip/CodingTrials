"""Build Python controls from independently authored reference functions."""
from inspect import getsource
from ..expanded import python_project
from . import variant


def make(key, title, spec, rows, ref, alt, one, two, three):
    def source(fn):
        return getsource(fn).replace("def " + fn.__name__ + "(", "def process(")

    code = source(ref)
    faults = {name: variant(code, edit) for name, edit in zip(
        ("boundary", "ordering", "retention"), (one, two, three))}
    return python_project(key, title, spec, rows, alt, code, source(alt),
                          variant(code, one, two), faults)
