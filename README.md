# CodingTrials

Measure how well a local coding model fixes software defects. CodingTrials gives the model a small project, runs its changes in an isolated Docker worker and scores both the first attempt and the result after one possible repair. Open the saved HTML dashboard to explore failures, reliability, speed and resource use offline.

**88 distinct projects · 4 domains · 4 difficulty levels · 28 cases per project**

[Choose projects](#choose-projects) · [Run a benchmark](#run-a-benchmark) · [Live dashboard](#live-dashboard) · [Understand the results](#understand-the-results)

## Start with a prompt

Load a model and enable its local OpenAI-compatible API. Paste this into Strata or another coding agent with terminal access on that machine. A complete run takes **264 to 528 generation requests** and can take several hours.

```text
Use my existing CodingTrials checkout if it has the controller launcher
and supports --profile complete.
Otherwise clone https://github.com/karlphillip/CodingTrials.git into a fresh
directory. Follow the README for this platform. Keep my settings, other
worktrees, receipts and results intact. Do not start a second controller.

Run the complete benchmark on the loaded local model across all domains
and difficulties. Use the supported local gateway and automatic transport.
Verify the exact served ID and context. Keep credentials out of commands
and logs. If an endpoint or model is ambiguous, ask me.

Prepare the Linux Docker worker if missing on a fresh install. Verify
the complete profile's controls. List the selected projects and use a
fresh label. Plan first and verify distinct generation seeds, zero requests, 88 projects,
3 repeats, 264 direct trials and at most 264 repairs. Then remove only
--plan and run once. Monitor that same process through completion.
On interruption preserve all files and report the checkpoint. Do not
retry or resume automatically. Verify the saved report, give me the
dashboard path and summarize scores by domain, repairs, time and memory.
```

For a smaller run, replace the scope and counts in the prompt with a row below. Ask for `--smoke` to try one unranked project per selected domain with one repeat.

## Choose projects

The [domain catalogs](domains/README.md) describe each project, its goal, expected behavior, difficulty and collection membership. Domain refers to the problem being solved. A vision project can use either Python or C++.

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
| Everything | `--profile complete` | 88 | 264 |
| One domain | `--profile complete --domain python` | 21 | 63 |
| One difficulty | `--profile complete --difficulty advanced` | 24 | 72 |
| Both | `--profile complete --domain graphics --difficulty expert` | 6 | 18 |
| Both | `--profile complete --domain cpp --difficulty challenge` | 9 | 27 |

Choose `python`, `cpp`, `vision` or `graphics`. Difficulty accepts `intermediate`, `advanced`, `expert` or `challenge`. Omit either filter to include all its values. Specify `--profile complete` explicitly. Omitting the profile keeps the original 64-project default for existing scripts. The complete collection includes each current project once, even when several packs share it.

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
./controller.sh setup --profile complete --jobs 2
./controller.sh doctor --profile complete --require-ready
```

Setup verifies trusted controls without generation. It reuses matching receipts and creates separate ones for changed sources. Expect **88 distinct projects** verified. Even a filtered run requires the parent profile's controls.

## Run a benchmark

Substitute the local gateway URL, exact served model ID and configured context. These are example values. Use the Desktop API gateway published by your server. Keep an authorized key in `LEB_API_KEY` only if required. Never paste secrets into chat or use them as arguments.

```sh
export LEB_BASE_URL=http://127.0.0.1:47831/v1
export LEB_MODEL=your-served-model-id
export LEB_CONTEXT=131072
./controller.sh inspect
./controller.sh run ModelA --profile complete --plan
```

PowerShell equivalent

```powershell
$env:LEB_BASE_URL = 'http://127.0.0.1:47831/v1'
$env:LEB_MODEL = 'your-served-model-id'
$env:LEB_CONTEXT = '131072'
.\controller.cmd inspect
.\controller.cmd run ModelA --profile complete --plan
```

The plan checks controls, budgets and output paths with zero generation requests. Record quantization, runtime and hardware with `--quant`, `--runtime` and `--hardware` when available. Choose **one** run, review its plan, then remove only `--plan` to execute.

```sh
./controller.sh run ModelA --profile complete
```

For a focused run, for example, use `./controller.sh run Detail --profile complete --domain graphics --difficulty expert --plan`. For an unranked check add `--smoke` before planning. Use a fresh label per run. Optional `--telemetry` saves available RAM and GPU observations with the results.

### Reproducible requests

New runs use `--seed-policy distinct` by default. Each project, repetition and
stage has a fixed generation seed shared across models. The case seed controls
test inputs and order independently. Check the dashboard for missing or
mismatched provider reports and repeated replies. Even matching seed reports
cannot establish that a server applied the seed.

If the backend rejects seeds, stop. A fresh run using `--seed-policy omitted`
is available for such servers. Match all participants under the same policy.
Earlier results remain readable. They have a different protocol and cannot
be mixed with new scores. See [generation settings](docs/DASHBOARD.md#generation-settings).

## Live dashboard

In a second terminal, pass the run directory printed in the plan. The lightweight watcher needs no extra packages.

```sh
./controller.sh status runs/v4/complete/ModelA-all-projects --watch
```

For the interactive **Textual** dashboard, install its dependencies once in a virtual environment on the controller. On Windows open the WSL terminal for this step and change to the same checkout.

```sh
python3 -m venv ~/.venvs/codingtrials
. ~/.venvs/codingtrials/bin/activate
python -m pip install --require-hashes --only-binary=:all: -r requirements-monitor.txt
./controller.sh status runs/v4/complete/ModelA-all-projects --tui
```

On Windows you can also set `$env:CODINGTRIALS_PYTHON` to the absolute Linux path of that environment's `bin/python` and run `.\controller.cmd status runs/v4/complete/ModelA-all-projects --tui`.

The viewer refreshes every five seconds. Press **R** to refresh or **Q** to leave the benchmark running. It shows saved trials, estimated remaining time, session, per-domain results, requests, repairs and completion throughput. CPU and RAM cover the labeled system. On WSL it tries the Windows host first. GPU utilization, VRAM, temperature and power use NVIDIA's `nvidia-smi` when available. Missing readings stay unavailable. Live readings describe the machine now, even when viewing a completed run. The viewer verifies final results once. Press **R** to recheck the evidence.

If interrupted, check `status` and confirm no other writer is active. Preserve the folder. To resume, plan the exact original invocation with `--resume --plan`, then remove only `--plan`.

## Understand the results

A direct solve passes all 28 cases in every required build. A failed development check permits one repair. Only a repair passing development checks can replace the original. The assisted score includes that decision. Each selected domain has equal weight and each project within it has equal weight. With unequal domain sizes, the overall percentage can differ from raw passes divided by trials.

```sh
./controller.sh report runs/v4/complete/ModelA-all-projects
```

Open `report.html` in the run folder. Use `dashboard.json` for analysis and `trials.csv` for a spreadsheet. Keep the evidence folder and private ZIP together. They contain model replies and machine details. Compare models using the same profile, filters and protocol with `--match` pointing to the first completed run. [Dashboard guide](docs/DASHBOARD.md)

Use the [matched-run prompts](docs/MATCHED-RUNS.md) to compare several models. The dashboard shows all runs, then lets you inspect one pair. Check project wins, ties and losses, the exploratory interval and whether omitting one project reverses a lead before drawing conclusions.

## Development

The [benchmark projects](domains/) live at the repository root, grouped by domain. The [controller](controller/) runs those projects. Its [regression tests](controller/tests/) exercise the framework and launchers.

Run `./codingtrials.sh test` or `.\codingtrials.cmd test` for framework regression tests. Host fixtures use a C++20 compiler named `g++` with sanitizers. The full native fixture suite runs on Linux. These checks use fixtures and do not benchmark your loaded model.

[Repository map](domains/README.md) · [Contributing](CONTRIBUTING.md) · [Security](SECURITY.md) · [Technical guides and archived protocols](docs/README.md) · [Apache 2.0](LICENSE)
