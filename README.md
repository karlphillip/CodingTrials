# CodingTrials

Test local coding models against small software projects in an isolated Docker worker. The official **Challenge 4** benchmark runs **24 projects**, six each in Python, C++, computer vision and graphics.

1. **Budgeted solve** — one answer with up to 16,384 completion tokens.
2. **Timed recovery** — only failed projects continue. The model revises its previous answer until it passes or one shared 360-second deadline expires. The controller sends no token cap in this round.

The report shows first-round solves, recovered failures, final solves, time per round and total elapsed time. [Scoring rules](docs/TWO-ROUND.md#scoring-and-time) · [Run a benchmark](#run-a-benchmark) · [Live dashboard](#live-dashboard)

## Start with a prompt

Load a model in Strata and paste this into a coding agent with terminal access on that machine.

```text
Use my CodingTrials checkout or clone https://github.com/karlphillip/CodingTrials.git.
Follow docs/TWO-ROUND.md. Benchmark the loaded model once on all of Challenge 4.
Detect and record its settings, verify the plan and return the verified dashboard.
Keep settings and previous results intact. Stop on infrastructure errors.
```

For another model add `Match the first scored run at <folder>.` For a quick unranked check add `Smoke only.`

## Choose projects

The [domain catalogs](domains/README.md) describe each project, its goal, expected behavior, difficulty and collection membership. Domain refers to the problem being solved. A vision project can use either Python or C++.

The current challenge builds on 20 earlier projects. List its complete selection with `./controller.sh list --profile challenge-4`. Use `benchmark --domain cpp` for an unranked six-project subset.

The table below shows the separate, frozen `complete` collection for historical comparisons. Each domain also has one new Challenge 4 project, giving **92 distinct projects** in the repository.

| Domain | Intermediate | Advanced | Expert | Challenge | Total |
| --- | ---: | ---: | ---: | ---: | ---: |
| [Python](domains/python/catalog.json) | 4 | 6 | 6 | 5 | 21 |
| [C++](domains/cpp/catalog.json) | 4 | 6 | 6 | 9 | 25 |
| [Computer vision](domains/vision/catalog.json) | 4 | 6 | 6 | 5 | 21 |
| [3D graphics](domains/graphics/catalog.json) | 4 | 6 | 6 | 5 | 21 |
| **All** | **16** | **24** | **24** | **24** | **88** |

Use the same selection arguments with `list` and `run`. Listing works without a worker or model. Add `--json` for machine-readable descriptions.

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

Substitute the local gateway URL, exact served model ID and configured context. These are example values. Use the Desktop API gateway published by your server. Keep an authorized key in `LEB_API_KEY` only if required. Never paste secrets into chat or use them as arguments.

```sh
export LEB_BASE_URL=http://127.0.0.1:47831/v1
export LEB_MODEL=your-served-model-id
export LEB_CONTEXT=131072
./controller.sh inspect
./controller.sh benchmark ModelA --model-version Q5 --effort high --drafting DFlash --loops off --pictures on --strata-version 0.2.46 --engine-version 0.1.97 --plan
```

PowerShell equivalent

```powershell
$env:LEB_BASE_URL = 'http://127.0.0.1:47831/v1'
$env:LEB_MODEL = 'your-served-model-id'
$env:LEB_CONTEXT = '131072'
.\controller.cmd inspect
.\controller.cmd benchmark ModelA --model-version Q5 --effort high --drafting DFlash --loops off --pictures on --strata-version 0.2.46 --engine-version 0.1.97 --plan
```

Use actual settings in place of these examples. The model name defaults to the served ID. Use `--model-name` to supply a display name. UTC date, generation seeds and device telemetry are automatic. The plan checks controls, budgets and output paths with zero generation requests. Review the plan, then remove only `--plan` to execute.

Use `--smoke` for four unranked tasks. For subsequent models add `--match runs/v5/challenge-4/ModelA-all-projects`. See the [operator guide](docs/TWO-ROUND.md) for seed handling, additional models and the `--effort-only` comparison. The older `run` command and its [archived options](docs/README.md) remain available for reproducing historical protocols.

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

## Development

The [benchmark projects](domains/) live at the repository root, grouped by domain. The [controller](controller/) runs those projects. Its [regression tests](controller/tests/) exercise the framework and launchers.

Run `./codingtrials.sh test` or `.\codingtrials.cmd test` for framework regression tests. Host fixtures use a C++20 compiler named `g++` with sanitizers. The full native fixture suite runs on Linux. These checks use fixtures and do not benchmark your loaded model.

[Repository map](domains/README.md) · [Contributing](CONTRIBUTING.md) · [Security](SECURITY.md) · [Technical guides and archived protocols](docs/README.md) · [Apache 2.0](LICENSE)
