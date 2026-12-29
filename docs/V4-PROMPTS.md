# Run CodingTrials with a coding agent

Paste **one** prompt into Strata, Codex or another agent that can access your local checkout and run terminal commands. The agent operates CodingTrials. The model you load in the local OpenAI-compatible server answers the benchmark through its chat API. A hosted chat without access to the machine can explain the steps but cannot start the run.

Load one model and enable its local API. If the agent cannot see the endpoint, tell it the server's current loopback URL and configured context length. Keep keys out of chat. Check the [machine requirements](../README.md#check-the-laptop) before first use.

## Pick a prompt

For [Challenge 3, monitoring and token-budget studies](PREVIEW-5.md) use the Preview 5 instructions. For the optional eight-project engineering track use the [Challenge prompts and instructions](CHALLENGE.md). The following examples use the default preview.

### First run

```text
Use my CodingTrials checkout if it has docs/V4-PROMPTS.md. Otherwise
clone https://github.com/karlphillip/CodingTrials.git into a fresh folder.
Follow docs/V4-PROMPTS.md. Prepare the worker if needed and run one v4
preview smoke test across all four domains with my loaded local model.
Verify the report, give me its path and stop there.
```

If your checkout predates this guide, you can first ask the agent to fetch origin and fast-forward a clean local main to origin/main. Keep any modified or diverged checkout intact. A fresh clone in a different folder also works.

### Check the plan without generating solutions

```text
Follow docs/V4-PROMPTS.md. Prepare the worker if needed and plan a scored
v4 preview run for C++ only. Show the model, context, domain, trial count,
protocol and output path. Stop after the plan. No chat completions.
```

### Score one domain

```text
Follow docs/V4-PROMPTS.md and run one scored v4 preview benchmark for
Vision only using the loaded local model. Verify and summarize the result.
```

Replace Vision with Python, C++ or Graphics. For a single unranked project, change “scored v4 preview benchmark” to “v4 preview smoke test”.

### Score all four domains

```text
Follow docs/V4-PROMPTS.md and run one scored v4 preview benchmark across
all four domains using the loaded local model. Verify and summarize the result.
```

### Check progress or resume

```text
Follow docs/V4-PROMPTS.md. Check progress on my current v4 preview run.
Report saved trials, last update and controller state. Read only.
```

```text
Follow docs/V4-PROMPTS.md. Resume my interrupted v4 preview run once,
using its original settings. Stop if a controller is active or the plan
differs. Verify the report on completion.
```

### Compare a second model

Load the second model first. Identify the first run by label or extracted folder if you have several.

```text
Follow docs/V4-PROMPTS.md. Verify my previous scored Vision run, then
benchmark the currently loaded model once on Vision using that folder as
the match target. Stop on any mismatch. Compare both verified runs with
the original first. Report the two scores and differences in percentage points.
```

### View existing results

```text
Follow docs/V4-PROMPTS.md. Build an offline dashboard and JSON export
from my completed CodingTrials runs. Use only verified, compatible runs.
Tell me where to open it. No model requests or test replays.
```

Give the agent the run labels or folders to select specific results. One run is enough.

## Instructions for the agent

Follow only the requested operation. Use the 64-project preview by default. For Challenge 3 or token-budget studies follow [PREVIEW-5.md](PREVIEW-5.md). For Challenge 2 follow [CHALLENGE-2.md](CHALLENGE-2.md). For an original Challenge request, follow [CHALLENGE.md](CHALLENGE.md) for its worker checks, selection and budgets. A smoke run ends after its own report. For progress, resume, dashboard export or evidence verification, go directly to [progress and results](#progress-and-results).

### 1. Find the checkout and launchers

Work from the repository root. Record the branch, commit and working tree status. Leave tracked files, running jobs, existing results and server settings alone. If this checkout lacks the requested launcher or has incompatible local changes, explain what is missing. Do not reset or discard work.

| Machine | Worker and model commands | v4 preview commands |
| --- | --- | --- |
| Windows PowerShell | `.\codingtrials.cmd` | `.\controller.cmd` |
| Linux | `python3 -B codingtrials.py` | `python3 -B -m controller` |

Use the launchers' automatic controller and transport selection. Append each command below to the appropriate launcher. Run the benchmark from the user's machine. Keep task sources, reference solutions, answers, patches and withheld cases out of the operator chat. The harness handles all prompts, grading and repairs.

### 2. Check the worker and identify the model

1. Use the worker launcher for `v3 doctor`. If ready, reuse its verified image and receipt. On a fresh machine, `setup` provisions the shared worker and checks 40 controls. If the worker already exists and only the v3 receipt is missing, go straight to `v3 setup --jobs 2`. Run that step after a fresh setup too. First setup can download packages. Preserve existing receipts and stop on mismatches.
2. Require `v3 doctor --require-ready` to succeed with 64 controls. Report missing prerequisites or a specific failed check. Never run submissions directly on the host.
3. Use the endpoint supplied by the user, `LEB_BASE_URL` or the server's displayed local API setting. Use the worker launcher for `models --base-url URL --transport auto`, replacing URL with the current `http://127.0.0.1:PORT/v1`. No port scans, proxy or networking changes. Keep an optional `LEB_API_KEY` in the process environment only.
4. Confirm the exact served ID and active context from the listing or server settings. If the endpoint, loaded model or configured context is ambiguous, ask for the missing value. Never guess a port or substitute a model's advertised maximum context. Supply `LEB_BASE_URL`, `LEB_MODEL` and `LEB_CONTEXT` to each v4 invocation in its process environment. Alternatively supply `--base-url`, `--model` and `--context` on each run command. Record known quantization, engine, reasoning effort, drafting, hardware and power mode in `--quant`, `--runtime` and `--hardware`. Mark unconfirmed details unknown.

### 3. Plan the requested scope

Use the v4 launcher from here on. Choose a unique label beginning with a letter or digit. Keep it unchanged between plan and execution. Map Python, C++, Vision and Graphics to `python`, `cpp`, `vision` and `graphics`. Use `--domain all` or omit the flag for the full selection. Never silently broaden a requested domain.

These examples assume the model environment from step 2. Use just the matching row, substituting the requested domain and a fresh label.

| Request | Command after the v4 launcher | Projects × repeats | Generation requests |
| --- | --- | ---: | ---: |
| Smoke, one domain | `run SmokeOne --domain vision --smoke --plan` | 1 × 1 | 1–2 |
| Smoke, all | `run SmokeAll --smoke --plan` | 4 × 1 | 4–8 |
| Scored, one domain | `run VisionA --domain vision --plan` | 16 × 3 | 48–96 |
| Scored, all | `run AllA --plan` | 64 × 3 | 192–384 |

For a matched challenger, run `report FOLDER_A` first. Use the original scored v4 folder and the same scope. Add `--match FOLDER_A` before planning. Use the new model's actual metadata. Require the exact same protocol ID. Never edit either manifest to make it match.

Verify the plan's label, model, context, domain, smoke flag, project count, repeats (`trials`), protocol, output and `requests_sent = 0`. The total trial count equals `direct_budget`. The repair budget is the maximum additional requests. **Stop here for a plan-only request.**

### 4. Execute once

Check that the server selection is unchanged. For an authorized run remove only `--plan` and execute once. Use a persistent terminal or supervised process for long runs. Record the job ID and log location. Keep logs private and outside the run folder. If the agent shares the model server, avoid competing inference while the job runs.

A tool timeout or quiet chat can leave a controller running. Check the actual process before taking any action. On a controller error, preserve the checkpoint and report the last completed trial and error. Do not automatically retry, edit submissions or rerun failed tasks.

### Progress and results

- **Existing dashboard or comparison.** Use the [offline exporter](DASHBOARD.md#visualize-existing-runs) with the v4 launcher. Skip worker setup, model discovery and inference. For explicitly requested folders, preserve their order. If the selection is ambiguous, ask which run labels to use. For multiple protocols or scopes, export separately. Never mix smoke tests with scored results. Choose a fresh output name outside all run folders and give the user both paths.
- **After a new run.** The v4 launcher creates the dashboard and JSON automatically. Provide the paths to `report.html` and `dashboard.json`, plus both comparison paths for a matched run. If a separate export fails, check whether the benchmark completed and retry only the offline export with fresh filenames.
- **Progress.** Check the specific controller process, newest session state, last update and saved row count in `results.jsonl`. Read counts only. The target is the direct budget, including both stages in each saved row. Distinguish an active process, an interrupted checkpoint and a verified completion. If multiple runs fit, ask for the label.
- **Resume only when requested.** Confirm the controller stopped, the folder is incomplete and its output ZIP is absent. Verify the worker and loaded model as in step 2. Reuse the original checkout, label, endpoint, model, context, metadata, GPU setting, scope and smoke flag. Read only needed metadata fields from `manifest.json`. Repeat the original run command with `--resume --plan`. Require the saved protocol ID and output path to match. Execute once with only `--plan` removed. An unsaved reply may require another request. Leave conflicting files intact.
- **Verify.** Run `report FOLDER` on the extracted v4 run directory. For example, `report runs/v4/VisionA-vision-projects`. A successful report verifies the saved evidence. A smoke folder ends in `-smoke`. For two matched runs, also run `compare FOLDER_A FOLDER_B`. Its deltas are B minus A.
- **Summarize.** Give the model ID, scope, smoke or scored status, strict first-attempt and assisted counts and percentages, repairs, requests, elapsed active time, protocol ID, verified completion digest and local paths to `report.html` and the ZIP if present. Get totals from `scores.json` and the digest from `complete.json`. Label missing usage unknown. Report any interruption. Never publish raw evidence or claim completion from a row count alone.

See the [v4 command reference](V4.md) for all settings and output paths.
