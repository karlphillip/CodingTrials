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

Use the repository root in PowerShell. On Linux replace `.\ct4.cmd` with `python3 -B -m ct4`. Supply full extracted run folders with their original evidence. These examples use placeholder folder names.

```powershell
.\ct4.cmd dashboard runs/v4/Vision-A-vision-projects --out runs/v4/vision-review.html

.\ct4.cmd dashboard runs/v3/A-projects runs/v3/B-projects --out runs/v3/comparison.html

.\ct4.cmd dashboard runs/v4/A-all-projects runs/v4/B-all-projects runs/v4/C-all-projects --out runs/v4/three-models.html
```

Choose a new HTML filename in an existing directory outside the inputs. The command also writes a sibling JSON file with the same stem. It checks every input's completion digest, evidence and scores without requesting model responses, starting Docker or rerunning submissions. It refuses to overwrite either output. For more than two runs, use the model selectors to change the displayed pair.

Multi-run dashboards require distinct completed runs with identical protocol IDs. Each unranked smoke run can be viewed individually. Separate domains, different settings bound by the protocol and different benchmark versions belong in separate dashboards.

This release writes **4.0.0-preview.3** results. The exporter also reads verified v3, preview.1 and preview.2 folders. Original archives keep their historical reports. Finish interrupted earlier runs on their original revisions ([preview.1](https://github.com/karlphillip/CodingTrials/commit/c1f7b029d63c101ed8e343f870bcdb17814a8224163a9ee6952edef7105604ab) or [preview.2](https://github.com/karlphillip/CodingTrials/commit/5ef59cd750477573cfc5d89bc54dd4cfb203d4d4a498211205b0810bf9ff4ae0)). Existing v2 evidence uses its original launcher.

[Challenge](CHALLENGE.md) dashboards include `pack: challenge-1` in JSON. A full Challenge run covers C++ and Graphics. It cannot be combined with a default run or a different repeat count. The offline `calibrate` command analyzes compatible runs without changing any score.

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
