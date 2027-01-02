# CodingTrials

Test local coding models against small software projects in an isolated Docker worker. The official **Challenge 4** benchmark runs **24 projects**, six each in Python, C++, computer vision and graphics.

1. **Budgeted solve** — one answer with up to 16,384 completion tokens.
2. **Timed recovery** — only failed projects continue. The model revises its previous answer until it passes or one shared 360-second deadline expires. The controller sends no token cap in this round.

The report shows first-round solves, recovered failures, final solves, time per round and total elapsed time. [Scoring rules](docs/TWO-ROUND.md#scoring-and-time) · [Run a benchmark](#run-a-benchmark) · [Live dashboard](#live-dashboard)

## Start with a prompt

With the model loaded and the worker ready, give your local agent one sentence.

```text
Run the default CodingTrials benchmark once on the loaded model and show me the verified report.
```

For a comparison, add the first scored run's folder. The controller checks the plan before generation. A smoke test is optional and costs additional model time.

For new [Challenge 9 pilot runs](docs/TWO-ROUND.md#challenge-9-pilot-revision-21), use `--profile challenge-9-pilot-r2.1`. Its 16 unranked projects include clarified shadow filtering and stereo matching instructions. Each miss gets 300 seconds for recovery. Keep `--profile challenge-9-pilot-r2` for existing revision 2 runs and matched comparisons. All Challenge 9 profiles require the separate ThreadSanitizer check to detect a race in each deliberately unlocked reference.

The [Challenge 9 pilot](docs/TWO-ROUND.md#challenge-9-pilot) adds **16 unranked projects** under `--profile challenge-9-pilot`. The first attempt keeps its 16,384-token, 360-second limits. Each missed project gets 300 seconds shared across recovery attempts.

Use [Challenge 8.1](docs/TWO-ROUND.md#challenge-81) for new runs with explicit flag masks and weighted percentile definitions. The original Challenge 8 profile remains available for replay and matched comparisons.

The [Challenge 8 collection](docs/TWO-ROUND.md#challenge-8) adds **32 ranked projects** under `--profile challenge-8`. Solve exact planning problems in Python, implement eight concurrent C++20 services, infer optimal trajectories from OpenCV measurements and build multi-pass software renderers. Development feedback locates the first differing value, including frame and pixel coordinates for graphics.

The [Challenge 8 pilot](docs/TWO-ROUND.md#challenge-8-pilot) adds **eight unranked projects** under `--profile challenge-8-pilot`. Two projects per domain test cancellation and recovery, concurrent progress and ownership, occlusion and stereo reconstruction, and multi-pass rendering. The pilot uses the Challenge 7 time and token budgets.

The [Challenge 7 collection](docs/TWO-ROUND.md#challenge-7) adds **32 multi-file projects** under `--profile challenge-7`. It covers streaming and asynchronous Python, concurrent C++20 services, OpenCV camera sequences and two-frame software rendering. The report separates first and last attempt outcomes and flags domains with a perfect score.

The [Challenge 6 collection](docs/TWO-ROUND.md#challenge-6) adds **32 multi-file projects** under `--profile challenge-6.1` (original `challenge-6` preserved for historical runs). Each combines two transformations and an exact optimization stage. All eight C++ projects exercise concurrent snapshots. The primary metric is first-attempt correctness, with perfect domains reported separately before and after repair.

The [Challenge 5 collection](docs/TWO-ROUND.md#challenge-5) adds **32 projects** under `--profile challenge-5`. It ranks full runs by first-attempt solves. Try `--profile challenge-5-calibration` for an unranked eight-project sample. The original [pilot](docs/TWO-ROUND.md#challenge-5-pilot) keeps its own profile, receipt and reports. The [supplemental audit](docs/TWO-ROUND.md#supplemental-challenge-4-audit) checks 32 additional cases separately from official scores.

## Choose projects

The [domain catalogs](domains/README.md) describe each project, its goal, expected behavior, difficulty and collection membership. Domain refers to the problem being solved. A vision project can use either Python or C++.

Challenge 4 builds on 20 earlier projects. List its complete selection with `./controller.sh list --profile challenge-4`. Use `benchmark --domain cpp` for an unranked six-project subset.

The table below shows the separate, frozen `complete` collection for historical comparisons. Each domain adds one Challenge 4 project, two Challenge 5 pilot projects, eight projects each in Challenges 5, 6 and 7, and two Challenge 8 pilot projects, giving **204 distinct projects** in the repository.

| Domain | Intermediate | Advanced | Expert | Challenge | Total |
| --- | ---: | ---: | ---: | ---: | ---: |
| [Python](domains/python/catalog.json) | 4 | 6 | 6 | 5 | 21 |
| [C++](domains/cpp/catalog.json) | 4 | 6 | 6 | 9 | 25 |
| [Computer vision](domains/vision/catalog.json) | 4 | 6 | 6 | 5 | 21 |
| [3D graphics](domains/graphics/catalog.json) | 4 | 6 | 6 | 5 | 21 |
| **All** | **16** | **24** | **24** | **24** | **88** |

For the historical profiles below, use the same selection arguments with `list` and `run`. Listing works without a worker or model. Add `--json` for machine-readable descriptions.

| Selection | Arguments | Projects | Scored trials |
| --- | --- | ---: | ---: |
| Historical collection | `--profile complete` | 88 | 264 |
| One domain | `--profile complete --domain python` | 21 | 63 |
| One difficulty | `--profile complete --difficulty advanced` | 24 | 72 |
| Both | `--profile complete --domain graphics --difficulty expert` | 6 | 18 |
| Both | `--profile complete --domain cpp --difficulty challenge` | 9 | 27 |

Choose `python`, `cpp`, `vision` or `graphics`. Difficulty accepts `intermediate`, `advanced`, `expert` or `challenge`. Omit either filter to include all its values. Specify `--profile complete` explicitly. Omitting the profile keeps the original 64-project default for existing scripts. The complete collection includes each of its original projects once, even when several packs share it.

## Check the laptop

You need Git, Python 3.11 or newer and Docker running Linux containers. The model stays on the host. Docker supplies the grading toolchain. Keep the model API on loopback. The optional live viewer has two extra Python dependencies.

| Host | Benchmark launcher | Framework launcher | Controller |
| --- | --- | --- | --- |
| Windows PowerShell | `.\controller.cmd` | `.\codingtrials.cmd` | WSL with Python and Docker access. Windows-hosted models also need `node.exe` on the WSL path. |
| Linux | `./controller.sh` | `./codingtrials.sh` | Native Python and Docker |
| macOS | `./controller.sh` | `./codingtrials.sh` | Native Python and Docker Desktop with Linux containers |

Run commands from the checkout root. On Windows substitute the corresponding `.cmd` launcher for each `.sh` example. The launcher selects transport automatically. Use `CODINGTRIALS_DISTRO` to choose a Windows distribution. macOS coverage includes launchers, offline plans with fixtures and the terminal UI. Live model serving, Docker grading on Apple hardware and Apple GPU counters are outside that coverage.

```sh
git clone https://github.com/karlphillip/CodingTrials.git
cd CodingTrials
./controller.sh list --profile complete --domain vision --difficulty expert
```

### Prepare the worker once

Check for the image with `docker image inspect local-engineering-bench:2` in the controller's Docker environment. **Only on a fresh installation with no existing image**, run `python3 -B -m tools.build_worker` from the checkout root in the controller environment. This uses the [pinned Debian base](tools/docker/Dockerfile) and downloads packages at build time. Avoid building the frozen Dockerfile directly, which skips the pin. If a previously used image is missing, restore it to preserve comparability.

```sh
./controller.sh setup --profile challenge-4 --jobs 2
./controller.sh doctor --profile challenge-4 --require-ready
```

Setup verifies trusted controls without generation. It reuses matching receipts and creates separate ones for changed sources. Expect **24 verified projects**. For a historical collection use its profile on both commands. Even a filtered run requires the parent profile's controls.

## Run a benchmark

Save the settings once in a Git-ignored file such as `model.local.json`. Use the loaded model's actual values and local gateway. Keep credentials out of the file.

```json
{
  "base_url": "http://127.0.0.1:47831/v1",
  "model": "your-served-model-id",
  "model_version": "Q5",
  "context": 131072,
  "effort": "high",
  "drafting": "DFlash",
  "loops": "off",
  "pictures": "on",
  "strata_version": "0.2.46",
  "engine_version": "0.1.97"
}
```

Run the benchmark with a fresh label. On Windows use PowerShell.

```powershell
.\controller.cmd benchmark ModelA --config model.local.json
```

On Linux and macOS use the shell launcher.

```sh
./controller.sh benchmark ModelA --config model.local.json
```

This runs the full ranked suite. Add `--plan` to check the settings without generation, or `--smoke` for a separate four-project diagnostic. Individual flags override the file. The settings describe the server, so change reasoning effort in the serving UI before overriding `--effort`.

For subsequent models add `--match runs/v5/challenge-4/ModelA-all-projects`. See the [operator guide](docs/TWO-ROUND.md) for all settings and effort comparisons. The older `run` command and [archived options](docs/README.md) remain available for reproducing historical protocols.

## Live dashboard

In a second terminal, pass the run directory printed in the plan. The lightweight watcher needs no extra packages.

```sh
./controller.sh status runs/v5/challenge-4/ModelA-all-projects --watch
```

For the interactive **Textual** dashboard, install its dependencies once in a virtual environment on the controller. On Windows open the WSL terminal for this step and change to the same checkout.

```sh
python3 -m venv ~/.venvs/codingtrials
. ~/.venvs/codingtrials/bin/activate
python -m pip install --require-hashes --only-binary=:all: -r requirements-monitor.txt
./controller.sh status runs/v5/challenge-4/ModelA-all-projects --tui
```

On Windows you can also set `$env:CODINGTRIALS_PYTHON` to the absolute Linux path of that environment's `bin/python` and run `.\controller.cmd status runs/v5/challenge-4/ModelA-all-projects --tui`.

The viewer refreshes every five seconds. Press **R** to refresh or **Q** to leave the benchmark running. It shows saved trials, estimated remaining time, session, per-domain results, requests, repairs and completion throughput. CPU and RAM cover the labeled system. On WSL it tries the Windows host first. GPU utilization, VRAM, temperature and power use NVIDIA's `nvidia-smi` when available. Missing readings stay unavailable. Live readings describe the machine now, even when viewing a completed run. The viewer verifies final results once. Press **R** to recheck the evidence.

If interrupted, check `status` and confirm no other writer is active. Preserve the folder. To resume, plan the exact original invocation with `--resume --plan`, then remove only `--plan`.

## Understand the results

A project passes only when every required build passes all 28 cases. The final score counts a project once whether solved on the first attempt or recovered. Recovery rate uses only first-round failures as its denominator. Compare speed alongside correctness because the timed round depends on the machine.

```sh
./controller.sh report runs/v5/challenge-4/ModelA-all-projects
```

Open `report.html` in the run folder. Use `dashboard.json` for analysis and `trials.csv` for a spreadsheet. Keep the evidence folder and private ZIP together. They contain model replies and machine details. Compare models using the same profile, filters and protocol with `--match` pointing to the first completed run. [Comparison guide](docs/TWO-ROUND.md#compare-models)

### Generate an HTML report from a CSV

From the checkout, use Python 3.11+ with a copy of a two-round CSV. No model, worker or additional packages are needed.

```sh
python tools/report.py trials.csv --out reports/results.html
```

The standalone dark report runs offline. Select a project tile or timing bar to jump to its row. Filter by outcome to see which projects needed recovery. **Throughput** shows completion tokens per request-second for Round 1 and recovery separately. Select a dot to inspect a project or expand **Request details** to see individual attempts.

Compare 2 to 26 matching two-round CSVs in the order you want them displayed. Switch between **Budgeted** and **Final** scores, then expand a domain to compare project timings and retries. The throughput chart uses one scale across all runs. Check how many calls contributed to each rate.

```sh
python tools/report.py --compare glimmer.csv nemochonk.csv qwen4.csv --out comparison.html
```

All files must cover the same projects. The tool checks recorded protocol IDs and flags missing metadata. [CSV comparison details](docs/TWO-ROUND.md#compare-csv-files)

The preview recalculates scores from rows. New CSVs carry the run settings, elapsed time, framework revision and [request measurements](docs/TWO-ROUND.md#throughput). Older CSVs show only what they recorded. For evidence verification and official comparisons use the [complete run folder](docs/TWO-ROUND.md#verify-and-share-results).

To add throughput to an older Challenge 4 result, verify its full run folder and export a fresh CSV. This leaves the original files intact and sends no model requests.

```sh
python tools/report.py --export-csv runs/v5/challenge-4/ModelA-all-projects --out reports/ModelA.csv
```

## Development

The [benchmark projects](domains/) live at the repository root, grouped by domain. The [controller](controller/) runs those projects. Its [regression tests](controller/tests/) exercise the framework and launchers.

Run `./codingtrials.sh test` or `.\codingtrials.cmd test` for framework regression tests. Host fixtures use a C++20 compiler named `g++` with sanitizers. The full native fixture suite runs on Linux. These checks use fixtures and do not benchmark your loaded model.

[Repository map](domains/README.md) · [Contributing](CONTRIBUTING.md) · [Security](SECURITY.md) · [Technical guides and archived protocols](docs/README.md) · [Apache 2.0](LICENSE)
