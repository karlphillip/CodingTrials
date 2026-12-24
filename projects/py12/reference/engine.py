from graphlib import CycleError, TopologicalSorter


class Plan:
    def __init__(self, deps):
        self.deps = {i: set(v) for i, v in enumerate(deps)}

    def update(self, changes):
        updated = self.deps.copy()
        for i, deps in changes:
            updated[i] = set(deps)
        try:
            order = list(TopologicalSorter(updated).static_order())
        except CycleError:
            return [-2]
        dirty = {i for i in updated if updated[i] != self.deps[i]}
        for i in order:
            if dirty & updated[i]:
                dirty.add(i)
        self.deps = updated
        return sorted(dirty)
