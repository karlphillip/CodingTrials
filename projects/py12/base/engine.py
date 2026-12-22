class Plan:
    def __init__(self, deps):
        self.deps = list(deps)

    def update(self, changes):
        dirty = set()
        for i, deps in changes:
            if i in deps:
                return [-2]
            if deps != self.deps[i]:
                self.deps[i] = deps
                dirty.add(i)
        return sorted(dirty)
