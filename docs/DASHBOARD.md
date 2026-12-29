# Results dashboard

Open **report.html** from a completed v4 preview run in your browser. The file embeds its data and works offline, including when moved away from the original directory. No server, login or extra package is required. With JavaScript disabled it shows a basic score table.

## Read the results

- **First attempt** shows the first submitted answer. **After policy** includes accepted repairs. A repair replaces the original answer only when it passes development checks. A strict fix must then pass every withheld case and required build.
- The large percentage is the selected stage's score. **All repeats** counts projects that passed every trial. A four-domain run shows scores by domain. A scored single-domain run breaks the results down by difficulty.
- **Repair impact** includes all attempts. Accepted repairs can still fail withheld checks. Score changes are in percentage points.
- **Projects** lets you search, filter and sort. Expand a row to inspect the two verdicts, repair decision, number of cases passed and request time for each repeat. A stress miss passed the core cases but failed at least one stress case. Filters affect only the project list.
- **Run details** includes reliability, failure counts, timing, memory and token usage. A resumed run can omit unsaved work and idle gaps. Missing token or GPU data stays unknown.
- **Export JSON** saves the complete dashboard data, regardless of the current filter or selected pair. No network request is made.

A matched v4 run automatically generates a comparison in `<new-run>-comparison.html` and `<new-run>-comparison.json` beside the run directories. The original run is A. The challenger is B. Differences are B minus A. The individual report and ZIP are finalized first, so you can recover a failed comparison export without generating new answers.

## Visualize existing runs

Use the repository root in PowerShell. On Linux replace `.\controller.cmd` with `python3 -B -m controller`. Supply full extracted run folders with their original evidence. These examples use placeholder folder names.

```powershell
.\controller.cmd dashboard runs/v4/Vision-A-vision-projects --out runs/v4/vision-review.html

.\controller.cmd dashboard runs/v3/A-projects runs/v3/B-projects --out runs/v3/comparison.html

.\controller.cmd dashboard runs/v4/A-all-projects runs/v4/B-all-projects runs/v4/C-all-projects --out runs/v4/three-models.html
```

Choose a new HTML filename in an existing directory outside the inputs. The command also writes a sibling JSON file with the same stem. It checks every input's completion digest, evidence and scores without requesting model responses, starting Docker or rerunning submissions. It refuses to overwrite either output. Every run gets a permanent letter in input order (A, B, C, …, Z, AA, …) and a matching color in this export. The selectors change only **Compare a pair**.

Multi-run dashboards require distinct completed runs with identical protocol IDs. Each unranked smoke run can be viewed individually. Separate domains, different settings bound by the protocol and different benchmark versions belong in separate dashboards.

This release writes **4.0.0-preview.7** results. The exporter also reads verified v3 and preview.1 through preview.6 folders. Original archives keep their historical reports. Finish interrupted earlier runs on their original revisions ([preview.1](https://github.com/karlphillip/CodingTrials/commit/c1f7b029d63c101ed8e343f870bcdb17814a8224163a9ee6952edef7105604ab), [preview.3](https://github.com/karlphillip/CodingTrials/commit/fd3520970290d8eb9f0de72a1921c13fbe6850814d5ec37e1ae99170a2cd688b) or [preview.2](https://github.com/karlphillip/CodingTrials/commit/5ef59cd750477573cfc5d89bc54dd4cfb203d4d4a498211205b0810bf9ff4ae0)). Existing v2 evidence uses its original launcher.

[Challenge](CHALLENGE.md) dashboards include `pack: challenge-1` in JSON. A full Challenge run covers C++ and Graphics. It cannot be combined with a default run or a different repeat count. The offline `calibrate` command analyzes compatible runs without changing any score.

## Matched models and hardware

The cards, domain bars, project heatmap and project filters include all runs and update when you switch stages. The radar shows three or more domains in 25-point steps. Overlapping traces and points can coincide. The numeric table and legends retain every value. The scatter compares the selected score against whole-run completion throughput, including any repairs. Runs without throughput stay in its legend. Each difficulty group weights the represented domains equally.

Time and resource bars use separate scales per metric. **Lowest available RAM** is the smallest observed host headroom. Unknown values have no bar. Repetition compares exact first replies among projects with comparable replies. Use the count table for denominators.

The comparison table lists all included models and updates when you switch stages. The pair selectors show where both models passed, only one passed or both failed at the same project and repeat position. Matching positions do not imply matching generation seeds or independent draws.

Preview 5 adds request durations, completion tokens and finish reasons in `trials[].calls`. Truncations and generation timeouts include attempted repairs, even rejected ones. The `drafting` totals cover responses with valid numeric pairs from `timings`. Zero offers leave the acceptance rate undefined. No coverage leaves both counts unknown. These counters do not identify the drafting algorithm.

Add `--telemetry` on every model in a new comparison to collect host RAM, GPU temperature and GPU power alongside memory. It changes the protocol and requires GPU monitoring enabled. Sampling targets five-second intervals. The `device` summary reports separate coverage counts, min available RAM, peak values and estimated device energy in Wh. Energy uses trapezoidal integration between consecutive valid readings at most ten seconds apart within one session. Check `observed_s` before comparing estimates. Missing fields remain unknown. Device samples can include unrelated work and miss short peaks. No wall-plug or per-process energy is measured.

Single [budget studies](PREVIEW-5.md#study-generation-limits-separately) have individual dashboards. Compare caps with `budget-report` only.

## Diagnostic fields in new reports and offline exports

Scoring is unchanged. For example, a truncated direct answer with a rejected wrong-answer repair counts as one direct and one assisted budget miss. The repair itself has a wrong-answer development result. Expand the project to see both verdicts.

- `runs[].repetition.projects` groups direct replies, attempted repairs and selected replies separately. Each group records observed and distinct nonblank texts plus duplicates beyond the first. Exact UTF-8 bytes matter, including whitespace. All-identical requires at least two replies and full coverage of that group. A single repair cannot establish repetition.
- `repairs.same_reply_attempted` compares each original with its own repair. The `_accepted` variant uses only accepted repairs. `same_source_*` compares parsed file sets and excludes missing, truncated or unparseable submissions. Rates are fractions of comparable pairs with unknowns counted separately. Empty denominators yield null. No text or source digest is exported.
- `sampling` distinguishes schedule seed, requested temperature and output limit, and numeric provider reports. Releases through preview.6 sent no generation seed. The recorder accepts an explicit response seed and recognized numeric fields in sampling, generation_settings or effective_sampling objects. Check coverage before interpreting distinct or constant values. A reported seed is evidence from the provider. It does not prove that the engine honored it. Unreported settings remain unknown.
- `budget_misses` counts truncation and generation timeout together. Wrong answers and other failures are separate. A repair's development status is recorded even after rejection. A budget filter follows the displayed stage. Duplicate and unchanged-repair filters use all requests.
- `efficiency` uses completion tokens divided by summed request seconds, active seconds per assisted solve and completion tokens per assisted solve. All requests count once, including rejected repairs. Compare like hardware and runtime settings. Tokenizers and background activity can affect the measurements.
- `calibration` appears automatically for compatible scored runs with distinct served model IDs. Flags cover **all** included models, even when viewing just two. A perfect screening result is provisional. Review for saturation requires three or more distinct IDs and five repeats. Check model independence, budget misses and task validity before changing a project. No flag changes official scores.

[Challenge 2](CHALLENGE-2.md) uses `pack: challenge-2`. It includes all four domains.

## Generation settings

The plan and manifest contain `generation_seeds`. The default `distinct` mode
derives a positive integer from the UTF-8 string
`CodingTrials/generation/1/{project}/{repeat}/{stage}` using the exact project
ID, one-based decimal repeat and either `direct` or `repair`. Read the first
eight SHA-256 bytes as an unsigned big-endian integer, reduce modulo 2147483647
and add one. The schedule digest covers both stages per trial in schedule order,
even if the direct answer passes. Filtering, changing models, using a different
token cap or resuming leaves each matching position's seed intact. An omitted
seed requires explicit `--seed-policy omitted`. There is no automatic retry.

Expand any project for requested and reported seeds. In JSON, compare
`trials[].requested_seeds` with `trials[].sampling` by stage. Check
`sampling.seed_check` for matched, mismatched, unreported and omitted counts.
`sampling.warnings` flags mismatches, missing coverage and identical nonblank
replies across all comparable repetitions of a project. No warning changes
the score. Identical replies can occur even with different seeds. A seed echo
cannot prove reproducibility, independence or identical sampling across engines.

## JSON files

| File | Purpose |
| --- | --- |
| `dashboard.json` | Portable, versioned data behind the interactive view |
| `scores.json` | Verified aggregate scores, timing and repair totals |
| `results.jsonl` | One full grading record per completed trial, including both stages |
| `manifest.json` | Run configuration, model identity, protocol and project descriptors |
| `complete.json` | Completion digest covering the original evidence, including both new dashboard files |

The dashboard schema is `codingtrials.dashboard/1`. The top level records the version, protocol ID, scope (`domain`), smoke flag, context, repeats, domains, project catalog and an ordered `runs` array. Use each trial's `id` to look up its project. The run's `direct` and `assisted` objects include percentages on a 0–100 scale, counts, per-domain scores and timing. A trial contains the result at each stage, including the status, passed and total cases, stress failures and model request seconds. Assisted time includes the direct call. Use `request_s` for the whole run to avoid double counting.

```python
import json
from pathlib import Path

data = json.loads(Path("dashboard.json").read_text(encoding="utf-8"))
assert data["schema"] == "codingtrials.dashboard/1"
for run in data["runs"]:
    print(run["model"], run["direct"]["score"], run["assisted"]["score"])
```

The dashboard excludes prompts, answer source, reference code, case contents, server URLs, local paths and host details. It includes model IDs, quantization and user-supplied run labels. Avoid sensitive labels and review exports before sharing. Keep original results and ZIPs private. An exported view is a convenience copy. Verify the original run folder for an audit.

## Paired statistics

Use `controller.cmd compare A B` for a machine-readable comparison or `controller.sh dashboard A B C --out results.html` for a multi-run export. Both include `statistics` for the first attempt and after policy. Only verified runs with the same protocol can be compared. Single-run JSON and scores stay unchanged.

- **Read the direction first.** For B − A, a positive gap favors B. Wins, ties and losses count projects on which B had more, the same or fewer passing repeats. Every project gets one vote in these counts. Gaps use the official equal-domain weighting and can have a different direction from the raw counts.
- **Explore uncertainty.** Within each domain, sample the same number of projects with replacement, using the same project indices for every model. Keep all repeats together. Recompute domain averages, then average the domain gaps. Of 5,000 sorted gaps, discard the lowest and highest 125 and report the remaining range. The fixed analysis seed `20261229` is independent of generation seeds. The JSON reports percentage points, zero-based indices `a` and `b` and both stages in `statistics.stages`.
- **Check the limitations.** A 95% exploratory interval including zero leaves the direction uncertain. Few projects or very few disagreements can produce unstable or even zero-width intervals. A singleton domain makes its own and the overall interval unavailable. Fewer than five projects or fewer than two differing projects triggers a caution. These are display heuristics. Intervals describe sensitivity to this workload, with no adjustment for multiple comparisons or claim about unrelated projects.
- **Inspect stability.** The repeat scores are domain-weighted. A histogram bin at index `k` counts projects passing exactly `k` times, including zero. The final bin counts reliable projects. Repeats share inputs and can even yield identical text. A rank is one plus the number of strictly higher scores. The omission analysis removes one project from all runs, reweights the remaining projects within that domain, and reports rank ranges, pair reversals and newly tied leads. It skips any removal that would eliminate a domain.
