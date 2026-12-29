# CodingTrials

Measure how often a local coding model can fix a defect without breaking existing behavior. CodingTrials tests Python, C++20, computer vision and 3D graphics. One command runs a fixed suite against a local OpenAI-compatible chat endpoint and produces an offline HTML report with per-task evidence.

## Start with a prompt

Load a model in your local server, then paste this into Strata or another coding agent with terminal access on **the same machine**. The agent can handle the commands. You need [Docker and the controller prerequisites](#check-the-laptop). First use may download and build the worker.

```text
Use my CodingTrials checkout if it has docs/V4-PROMPTS.md. Otherwise
clone https://github.com/karlphillip/CodingTrials.git into a fresh folder.
Follow docs/V4-PROMPTS.md. Prepare the worker if needed and run one v4
preview smoke test across all four domains with my loaded local model.
Verify the report, give me its path and stop there.
```

This short, unranked check uses 4–8 generation requests. For a scored run, pick **one** of these prompts in the checkout.

```text
Follow docs/V4-PROMPTS.md and run one scored v4 preview benchmark for
Vision only using the loaded local model. Verify and summarize the result.
```

```text
Follow docs/V4-PROMPTS.md and run one scored v4 preview benchmark across
all four domains using the loaded local model. Verify and summarize the result.
```

Replace Vision with Python, C++ or Graphics for another domain. One domain takes 48 trials. All four take 192 trials and may run for hours. [More prompts and operator instructions](docs/V4-PROMPTS.md) cover planning without generation, monitoring, resuming and comparing models.

## CodingTrials v4 preview

[Run a single domain or the entire pack](docs/V4.md). The preview uses the 64 runnable v3 projects with a separate controller and results directory. Choose `python`, `cpp`, `vision` or `graphics`. Omitting `--domain` runs all four.

```powershell
.\ct4.cmd list --domain vision
.\ct4.cmd list
```

On Linux use `python3 -B -m ct4`. Both examples work offline.

### Try the Challenge track

[Preview 5 and Challenge 3](docs/PREVIEW-5.md) add four engineering projects to Challenge 2. Run 20 projects across four domains or five in one domain. You can also watch checkpoint progress with `status`, inspect a local model without generation and compare token budgets in a separate unranked study.

```text
Follow docs/PREVIEW-5.md. Prepare missing Challenge 3 controls on my
existing worker and run one unranked smoke across the four new projects.
Verify the report and open the dashboard. Stop before scored inference.
```

#### Challenge 2

[Challenge 2](docs/CHALLENGE-2.md) covers Python, multi-file C++20, computer vision and graphics. Run all 16 projects or just four in one domain. Each scored project has three repeats by default.

```text
Follow docs/CHALLENGE-2.md. Use my existing worker, verify the controls
and run the four-domain Challenge 2 smoke test once. Open the dashboard
and stop before scoring.
```

List Challenge 2 offline with `list --profile challenge-2`. For an upgrade, prepare the independent controls with `setup --profile challenge-2 --jobs 2`. The current release can verify earlier completed runs and [export updated views](docs/DASHBOARD.md) without inference. New scored comparisons require the same protocol.

#### Original Challenge collection

[Eight additional C++ and graphics projects](docs/CHALLENGE.md) test problems such as callback lifetime across threads, package relocation, mesh topology and camera precision. This is an opt-in pilot. Its difficulty has yet to be measured on frontier models. The default 64-project preview keeps its Intermediate, Advanced and Expert levels.

```text
Follow docs/CHALLENGE.md. Prepare the Challenge controls using my existing
worker, plan the two-project smoke test with my loaded model and show me
the plan. Stop before inference. Keep existing results and settings intact.
```

Use `list --profile challenge` to see the eight projects offline. A regular Challenge run takes 24 trials, or 12 for either domain. It produces its own scores, dashboard and JSON. The Pilot, Quick, Standard and Research design inventories remain for inspection only.

### View your results

Each completed v4 run produces an **offline dashboard** in `report.html` and a machine-readable `dashboard.json` in the same folder. Open the HTML directly in a browser. Switch between first attempts and results after the repair policy, compare domain scores, or expand a project to see what happened on each trial. The dashboard works without an internet connection.

Runs started with `--match` also produce a side-by-side comparison. To visualize existing results, give your local agent this prompt.

```text
Follow docs/V4-PROMPTS.md. Build an offline dashboard and JSON export
from my completed CodingTrials runs. Use only verified, compatible runs.
Tell me where to open it. No model requests or test replays.
```

[Dashboard commands and JSON format](docs/DASHBOARD.md) · [Agent instructions](docs/V4-PROMPTS.md#view-existing-results)

## CodingTrials v3

[Run v3](docs/V3.md) · [64 projects](docs/V3-PROJECTS.md) · [Strata prompts](docs/V3-STRATA.md)

V3 evaluates 16 projects per domain across three trials. Each solve requires all 28 cases, including 10 stress cases. The report separates initial accuracy, accepted repairs, repeated success, withheld failures and request cost. Model runs use the existing Docker image with their own v3 control receipt.

With the worker installed, run the following from the repository root in Windows Command Prompt. In PowerShell prefix the launcher with `.\`. On Linux substitute `python3 -B codingtrials.py` for `codingtrials.cmd`.

```bat
codingtrials.cmd test
codingtrials.cmd v3 setup
codingtrials.cmd v3 doctor --require-ready
codingtrials.cmd v3 list
```

These checks make no model requests. Start with the [four-project smoke test](docs/V3.md#try-four-projects) before full inference. A complete run uses 192 to 384 generation requests. Run folders and archives stay under `runs/v3/`.

During a run, open a second terminal and use `codingtrials.cmd v3 status --watch` for progress, per-domain results, repairs, throughput, GPU readings and an estimated finish time. [Monitoring options](docs/V3.md#monitor-a-run) include a read-only JSON snapshot and an explicit run folder.

## Frozen v2 commands

Commands without the `v3` prefix keep their original scoring and worker receipt. Historical v2 runs remain on their own protocol.

**Start here** · [Strata prompts](docs/STRATA.md) · [16 project descriptions](PROJECTS.md) · [Scoring and compatibility](docs/PROTOCOL.md)

| Track | Tasks | Cases | Withheld from feedback | Example |
|---|---:|---:|---:|---|
| `projects` (default) | 16 | 384 | 320 | Fix pitched depth registration or a scene graph transform |
| `functions` | 24 | 878 | 768 | Implement a stream parser or perspective-correct interpolation |

Both tracks give each domain 25% of the score. Compare models on the same track. A single project changes the overall score by 6.25 points.

## Check the laptop

From the repository root in **Windows Command Prompt**, run

```bat
codingtrials.cmd doctor
codingtrials.cmd test
codingtrials.cmd list --track projects
```

On **Linux**, use `python3 codingtrials.py` in place of `codingtrials.cmd`. In PowerShell, use `.\codingtrials.cmd`. The launcher selects the controller and local connection. The same task prompts and grader run in both workflows.

- The controller needs Linux, Python 3.11+ and a C++20 compiler named `g++` with sanitizer support. On Windows the launcher uses the default WSL distribution. Set `CODINGTRIALS_DISTRO` to choose another. Windows Python is optional.
- Model grading needs Docker with Linux containers. The worker supplies CMake, Ninja, OpenCV, NumPy and the language toolchains. Host tests use Python's standard library and trusted fixtures. Linux Node.js enables the optional loopback integration test.
- For a model served on Windows, install Node.js on Windows and make `node.exe` available to the controller. It connects directly to Windows loopback. No proxy, firewall changes or port forwarding are needed.

### Prepare the worker once

For a fresh installation use `codingtrials.cmd setup`. It runs the tests, builds the worker if missing and checks 40 known-good and known-broken pairs. The first build needs access to Debian packages and the base image. No model is contacted.

**Already ran Local Engineering Benchmark 2.0?** Keep the original Docker image. Instead of a fresh setup, point the launcher at the original control receipt. Replace the example path with its actual location.

```bat
codingtrials.cmd setup --reuse "/home/example/old-checkout/checks/worker.json"
codingtrials.cmd doctor --require-ready
codingtrials.cmd controls
```

The import checks the receipt against the installed worker, source, seed and all tasks. It refuses to rebuild a missing image or overwrite a different receipt. `controls` exercises the additional unscored tests. For an existing run, `report` can verify its results without Docker.

## Benchmark two models

Set the **current** server port. The port below is an example. Use the exact IDs returned by `models` and the actual context size configured on the server. Select each model in the server before benchmarking it.

```bat
set "LEB_BASE_URL=http://127.0.0.1:8080/v1"
codingtrials.cmd models
codingtrials.cmd run A --model MODEL_A --context 32768 --plan
codingtrials.cmd run A --model MODEL_A --context 32768
```

`--plan` checks the worker and settings without calling the endpoint or writing a run. Removing it starts inference. Pass `--quant`, `--hardware` and `--runtime` to record the configuration. An optional API key belongs in `LEB_API_KEY` in the process environment.

If you already have a compatible baseline, skip the first run. Use the original **extracted run directory** in place of `runs/A-projects`. For the second model, check its current port and ID again.

```bat
codingtrials.cmd run B --model MODEL_B --context 32768 --match runs/A-projects --plan
codingtrials.cmd run B --model MODEL_B --context 32768 --match runs/A-projects
codingtrials.cmd compare runs/A-projects runs/B-projects --html runs/paired.html
```

A mismatch stops the run before model discovery. Use `--track functions` for the separate function suite. Add `--resume` to the same command after an interruption. Completed runs and existing archives are protected from replacement.

## Inspect the evidence

```bat
codingtrials.cmd prompt cv14
codingtrials.cmd report runs/A-projects
codingtrials.cmd coverage runs/A-projects
codingtrials.cmd vision runs/A-projects
```

Each completed run has a local `report.html`, a CSV, JSON evidence, responses, decisions and a ZIP. The diagnostics validate saved project data. Only an explicit [offline replay](docs/PROTOCOL.md#extra-coverage) executes the saved submissions again.

Keep `runs/`, `checks/`, reports and ZIPs private. They may contain raw source, model responses and local configuration. Candidate code runs in a restricted container. Use a disposable machine if submissions are untrusted. The public repository includes reference solutions and case generators. Give the tested model only the prompts sent by the harness.

## Development

The v2 evaluator remains byte-compatible with Local Engineering Benchmark 2.0. Launch and reporting tools live outside the frozen scoring code. See [the development workflow](docs/PROTOCOL.md#changing-the-framework) before changing checksums or tasks.

[Apache License 2.0](LICENSE)
