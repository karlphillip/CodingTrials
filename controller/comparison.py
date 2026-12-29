"""Exploratory paired analysis of verified comparisons. Never reads model content."""

from collections import Counter
from itertools import combinations
from math import lcm
from random import Random

from tools.operations import need

DRAWS = 5000
SEED = 20261229  # Analysis only. Independent of task, schedule and generation seeds.


def _outcomes(run, projects, repeats, stage):
    rows = {(t["id"], t["trial"]): int(t[stage]["status"] == "pass") for t in run["trials"]}
    need(len(rows) == len(run["trials"]) == len(projects) * repeats
         and all((key, j) in rows for key in projects for j in range(1, repeats + 1)),
         "Unmatched project or repeat")
    return {key: tuple(rows[key, j] for j in range(1, repeats + 1)) for key in projects}


def _resample(groups, totals):
    """Reuse the exact same project draws across models. A row is a whole project."""
    rng = Random(SEED)
    for domain, keys in groups.items():
        n = len(keys)
        if n < 2:
            continue
        indices = [tuple(rng.randrange(n) for _ in keys) for _ in range(DRAWS)]
        samples = []
        for run in totals:
            values = [run[k] for k in keys]
            samples.append([sum(values[i] for i in draw) for draw in indices])
        yield domain, samples


def _result(diffs, samples, denominator):
    def pp(value):
        return round(100 * value / denominator, 4)

    observed = sum(diffs)
    wins = sum(d > 0 for d in diffs)
    losses = sum(d < 0 for d in diffs)
    interval = None
    warnings = []
    if samples is None:
        warnings.append("singleton_domain")
    else:
        samples.sort()
        tail = DRAWS // 40
        low, high = samples[tail], samples[-tail - 1]
        interval = [pp(low), pp(high)]
        if low <= 0 <= high:
            warnings.append("includes_zero")
        if low == high:
            warnings.append("no_resampled_spread")
    if len(diffs) < 5:
        warnings.append("fewer_than_five_projects")
    if wins + losses < 2:
        warnings.append("fewer_than_two_differing_projects")
    return dict(delta_pp=pp(observed), interval95_pp=interval, wins=wins,
                ties=len(diffs) - wins - losses, losses=losses, warnings=warnings)


def _pair(a, b, groups, totals, samples, scale, repeats, omitted):
    diffs = {k: totals[b][k] - totals[a][k] for k in totals[a]}
    denominator = scale * repeats * len(groups)
    overall = []
    draws = [0] * DRAWS if len(samples) == len(groups) else None
    domains = {}
    for domain, keys in groups.items():
        factor = scale // len(keys)
        values = [diffs[k] for k in keys]
        overall.extend(v * factor for v in values)
        deltas = None
        if domain in samples:
            s = samples[domain]
            deltas = [y - x for x, y in zip(s[a], s[b])]
            if draws is not None:
                for i, d in enumerate(deltas):
                    draws[i] += d * factor
        domains[domain] = _result(values, deltas, len(keys) * repeats)
    result = _result(overall, draws, denominator)
    gap = sum(overall)
    gaps = {key: scores[b] - scores[a] for key, scores in omitted.items()}
    flips = [k for k, v in gaps.items() if v * gap < 0]
    ties = [k for k, v in gaps.items() if gap and v == 0]
    if flips or ties:
        result["warnings"].append("lead_changes_on_omission")
    if not gap and any(gaps.values()):
        result["warnings"].append("tie_breaks_on_omission")
    sensitivity = dict(evaluated=len(gaps), reversals=flips, ties=ties,
                       delta_range_pp=[round(100 * v / denominator, 4)
                                       for v in (min(gaps.values()), max(gaps.values()))] if gaps else None)
    return dict(a=a, b=b, overall=result, domains=domains, leave_one_out=sensitivity)


def _stage(data, groups, stage):
    repeats = data["repeats"]
    projects = [k for keys in groups.values() for k in keys]
    runs = [_outcomes(run, projects, repeats, stage) for run in data["runs"]]
    totals = [{k: sum(row) for k, row in run.items()} for run in runs]
    # Integer units keep ties exact even with unequal domain sizes or one deletion.
    scale = lcm(*(n for keys in groups.values() for n in (len(keys), len(keys) - 1) if n))
    weights = {k: scale // len(keys) for keys in groups.values() for k in keys}
    scores = [sum(w * run[k] for k, w in weights.items()) for run in totals]
    omitted = {}
    for keys in groups.values():
        n = len(keys)
        if n == 1:  # Removing this project would change the domain mix.
            continue
        sums = [sum(run[k] for k in keys) for run in totals]
        for k in keys:
            omitted[k] = [scores[i] - sums[i] * (scale // n)
                          + (sums[i] - run[k]) * (scale // (n - 1))
                          for i, run in enumerate(totals)]

    def rank(values, i):
        return 1 + sum(value > values[i] for value in values)

    summaries = []
    for i, run in enumerate(runs):
        by_repeat = [round(100 * sum(w * run[k][j] for k, w in weights.items())
                           / (len(groups) * scale), 4) for j in range(repeats)]
        counts = Counter(totals[i].values())
        histogram = [counts[j] for j in range(repeats + 1)]
        ranks = [rank(values, i) for values in omitted.values()]
        summaries.append(dict(repeat_scores=by_repeat, passed_repeats_histogram=histogram,
                              reliable_projects=histogram[-1], rank=rank(scores, i),
                              rank_range_without_one=[min(ranks), max(ranks)] if ranks else None))
    samples = dict(_resample(groups, totals))
    pairs = [_pair(a, b, groups, totals, samples, scale, repeats, omitted)
             for a, b in combinations(range(len(runs)), 2)]
    return dict(runs=summaries, pairs=pairs)


def analyze(data):
    """Run indices are zero-based. Positive deltas and wins favor b over a."""
    need(len(data["runs"]) > 1 and not data.get("smoke") and not data.get("study"),
         "Statistics require a ranked comparison")
    groups = {d: sorted(p["id"] for p in data["projects"] if p["domain"] == d)
              for d in sorted(data["domains"])}
    need(groups and all(groups.values()) and data["repeats"] > 0, "Empty comparison")
    return dict(method="paired-project-bootstrap-by-domain/1", draws=DRAWS, seed=SEED,
                domain_sizes={d: len(keys) for d, keys in groups.items()},
                stages={s: _stage(data, groups, s) for s in ("direct", "assisted")})
