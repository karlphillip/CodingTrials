from engine import Plan


def solve(deps, transactions):
    graph = Plan(deps)
    out = []
    for changes in transactions:
        out += graph.update(changes) + [-1]
    return out
