"""Small analytic controls for comparisons, with no inference or replay."""

from copy import deepcopy
import unittest

from controller.comparison import analyze


def fixture(domains, *models, repeats=3):
    """models give the number of passing repeats for each project in order."""
    projects = [dict(id=str(n), domain=d) for n, d in enumerate(domains)]
    runs = []
    for model in models:
        trials = []
        for project, wins in zip(projects, model, strict=True):
            for j in range(1, repeats + 1):
                verdict = dict(status="pass" if j <= wins else "wrong_answer")
                trials.append(dict(id=project["id"], trial=j, direct=verdict, assisted=verdict))
        runs.append(dict(trials=trials))
    return dict(domains=sorted(set(domains)), repeats=repeats, projects=projects, runs=runs)


def first(data):
    return analyze(data)["stages"]["direct"]["pairs"][0]


class ProjectStatistics(unittest.TestCase):
    def test_equal_domain_weights_and_order_independence(self):
        data = fixture("aabbbb", [0]*6, [3, 3, 0, 0, 0, 0])
        result = analyze(data)
        stage = result["stages"]["direct"]
        pair = stage["pairs"][0]
        self.assertEqual(pair["overall"]["delta_pp"], 50)
        self.assertEqual(pair["overall"]["interval95_pp"], [50, 50])
        self.assertEqual(pair["overall"]["ties"], 4)
        self.assertEqual(pair["leave_one_out"]["delta_range_pp"], [50, 50])
        self.assertEqual(stage["runs"][1]["repeat_scores"], [50, 50, 50])
        self.assertEqual(stage["runs"][1]["passed_repeats_histogram"], [4, 0, 0, 2])
        data["projects"].reverse()
        data["domains"].reverse()
        data["runs"][1]["trials"].reverse()
        self.assertEqual(analyze(data), result)

    def test_repeated_draws_do_not_inflate_sample_size(self):
        pair = first(fixture("aaaa", [0, 0, 0, 1], [1, 0, 1, 0], repeats=1))
        self.assertEqual(pair, first(fixture("aaaa", [0, 0, 0, 3], [3, 0, 3, 0])))
        self.assertEqual(pair["overall"]["interval95_pp"], [-50, 100])
        self.assertIn("includes_zero", pair["overall"]["warnings"])
        self.assertEqual(pair["leave_one_out"]["ties"], ["0", "2"])

    def test_all_pairs_and_sensitivity(self):
        data = fixture("aaaa", [0]*4, [3, 2, 0, 0], [0, 3, 0, 0])
        s = analyze(data)["stages"]["assisted"]
        self.assertEqual([(p["a"], p["b"]) for p in s["pairs"]], [(0, 1), (0, 2), (1, 2)])
        p = s["pairs"][2]
        self.assertEqual(p["leave_one_out"]["reversals"], ["0"])
        self.assertEqual(s["runs"][1]["rank_range_without_one"], [1, 2])
        self.assertEqual(s["runs"][2]["rank_range_without_one"], [1, 2])
        self.assertEqual([p["overall"][k] for k in ("wins", "ties", "losses")], [1, 2, 1])
        self.assertIn("lead_changes_on_omission", p["overall"]["warnings"])

    def test_reversing_order_reverses_interval_and_outcomes(self):
        data = fixture("aabbb", [1, 2, 0, 1, 0], [3, 2, 1, 1, 1])
        x = first(data)["overall"]
        data["runs"].reverse()
        y = first(data)["overall"]
        self.assertEqual(x["interval95_pp"], [-v for v in reversed(y["interval95_pp"])])
        self.assertEqual(x["delta_pp"], -y["delta_pp"])
        self.assertEqual(x["wins"], y["losses"])

    def test_sparse_domains_and_ties(self):
        p = first(fixture("abb", [0, 0, 0], [3, 0, 0]))
        self.assertIsNone(p["overall"]["interval95_pp"])
        self.assertIsNone(p["domains"]["a"]["interval95_pp"])
        self.assertEqual(p["domains"]["b"]["interval95_pp"], [0, 0])
        self.assertEqual(p["leave_one_out"]["evaluated"], 2)
        self.assertIn("singleton_domain", p["overall"]["warnings"])
        self.assertIn("no_resampled_spread", p["domains"]["b"]["warnings"])
        p = first(fixture("aa", [0, 3], [3, 0]))
        self.assertIn("tie_breaks_on_omission", p["overall"]["warnings"])

    def test_unmatched_and_unranked_data_rejected(self):
        clean = fixture("aa", [0, 2], [1, 2])
        for bad in (dict(clean, smoke=True), dict(clean, study="token-budget"), deepcopy(clean)):
            if bad == clean:
                trials = bad["runs"][1]["trials"]
                trials[0] = trials[1]
            with self.assertRaises(ValueError):
                analyze(bad)
