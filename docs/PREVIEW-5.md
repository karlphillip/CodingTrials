# CodingTrials v4 Preview 5

The default preview still runs 64 projects at three difficulty levels. Use the optional Challenge 3 pack to explore harder engineering tasks. Use a separate budget study when a model runs out of generation tokens. Existing scores stay sealed.

## Run with Strata or another coding agent

Load a model in your local server, then paste one prompt into an agent that can run commands on the same machine.

```text
Use docs/PREVIEW-5.md in my CodingTrials checkout. Verify the current
model, prepare missing Challenge 3 controls on my existing Docker worker,
and run one unranked Challenge 3 smoke across the four new projects.
Verify the report and open the dashboard. Stop before scored inference.
Leave prior results, server settings and power settings alone.
```

```text
Follow docs/PREVIEW-5.md. Plan and run one scored Challenge 3 benchmark
for all four domains with three repeats. Use the loaded model, automatic
transport and --telemetry. Verify the report and summarize scores, failure
types, repair outcomes, draft coverage and resource measurements. Give
the protocol, completion digest, dashboard and private archive locations.
```

For one domain substitute "for Vision only" or another domain. To compare with an earlier Preview 5 run add "Verify and match FOLDER with --match. Stop if incompatible." For a dry run say "Plan only. Stop before sending any chat completions."

## Operator checks

Use the [platform and privacy instructions](V4-PROMPTS.md#1-find-the-checkout-and-launchers). Work from a clean tracked checkout. Leave existing private files and other worktrees alone. The root `benchmark-logs/` directory is ignored. Never add results or logs to Git. Check for an active controller before launching. Use the correct local model ID, context, quantization, runtime and hardware metadata. Record unknown values explicitly.

Windows examples use the launcher in PowerShell. On Linux substitute `python3 -B -m controller`. Examples assume `LEB_MODEL`, `LEB_CONTEXT`, `LEB_BASE_URL` and the usual `LEB_QUANT`, `LEB_RUNTIME` and `LEB_HARDWARE` values are set or supplied with the corresponding arguments. Prefer automatic transport.

```powershell
.\controller.cmd inspect
.\controller.cmd list --profile challenge-3
.\controller.cmd doctor --profile challenge-3
.\controller.cmd setup --profile challenge-3 --jobs 2
.\controller.cmd doctor --profile challenge-3 --require-ready
.\controller.cmd run Pilot --profile challenge-3 --smoke --plan
.\controller.cmd run TrialA --profile challenge-3 --telemetry --plan
```

- `inspect` reads the model listing and checks the exact served ID and any advertised context. A missing context or load state stays unknown. Verify those independently. For Strata use the current Desktop API gateway from host metadata. A 401 can indicate the wrong endpoint. Never search for keys, use an internal port as a workaround or put credentials in the prompt.
- For NemoChonk only, optionally give `inspect` or `run` an explicit `--engine-log PATH` for the current model. Verify the PID, file and startup beforehand. This reads the latest recognizable startup in the last 4 MiB of the engine log. The DMTP-5 expert count, expert top_k, routing mode and speculative-decode switch describe startup. Gateway sampling defaults and generic drafting labels have different meanings. The reader cannot bind a log to a live PID or establish actual request activity. On a run, the selected fields are added to the runtime description. No raw log lines are copied.
- Use `setup` only for missing controls with the existing worker. For a first installation see [worker setup](../README.md#prepare-the-worker-once). Require 20 verified controls for Challenge 3. Controls check two implementations, a faulty starter and three further faults per project. Receipts are specific to source and image. Keep older receipts.
- Plan only the requested mode. Verify the pack, model, context, domain, repeats, fresh folder and ZIP, request budgets and zero requests sent. A plan checks local inputs and controls. It does not check the live model. When authorized, remove only `--plan` and execute once. A failed trial is data. Do not retry, resume, or promote a smoke run automatically.
- Verify with `report FOLDER` after completion. Report direct and assisted scores separately. Keep answers, test data, patches and private archives local.

## Challenge 3

The 16 [Challenge 2](CHALLENGE-2.md) projects are retained. The four additions below are the new smoke selection. Their difficulty remains uncalibrated. Repeated projects across packs count once when describing coverage.

| Domain | New project | Engineering problem |
| --- | --- | --- |
| Python | PY-045 | Schedule inference jobs with dependencies, mode changes and sensor deadlines |
| C++20 | CP-045 | Pack aligned transient buffers across overlapping GPU passes in two translation units |
| Computer vision | CV-045 | Match stereo images across masked gaps using directional costs and left-right consistency |
| 3D graphics | CG-045 | Resolve multisample visibility, depth ties and perspective attributes at subpixel locations |

Every project uses 4 development, 14 withheld and 10 stress cases. A solve requires every case in every required build. A repair can be selected using development checks alone. All four domains carry equal weight in a full run.

| Scope | Projects | Repeats | Direct requests | Maximum repairs |
| --- | ---: | ---: | ---: | ---: |
| Smoke | 4 | 1 | 4 | 4 |
| Scored | 20 | 3 | 60 | 60 |
| Scored, one domain | 5 | 3 | 15 | 15 |
| Confirmation | 20 | 5 | 100 | 100 |

Use `--domain python`, `cpp`, `vision` or `graphics` for a single domain. Confirmation uses `--confirmation` and has its own protocol. Outputs go under `runs/v4/challenge-3/`.

## Follow a run

```powershell
.\controller.cmd status runs/v4/challenge-3/TrialA-all-projects --watch
.\controller.cmd status runs/v4/challenge-3/TrialA-all-projects --json
.\controller.cmd report runs/v4/challenge-3/TrialA-all-projects
```

Once a run has started, `status` checks the schedule and last saved row, session and writer lock. It reports the next unsaved trial. The ETA uses completed trial durations and excludes offline gaps. `--watch` refreshes every five seconds while the lock indicates a running or finalizing controller. A stale active session with a released lock is incomplete. An inaccessible lock leaves activity unknown. Check the actual process before considering a resume. A verified completion requires offline report validation. Status never resumes a run.

## Study generation limits separately

```text
Follow docs/PREVIEW-5.md. Plan only the three unranked token-budget
studies for CG-032 in Challenge 2, using my current model and a fixed
runtime and hardware description. Show each protocol and output path.
Stop without inference.
```

Use a Challenge profile with its own verified controls. The following plans use three repeats per cap, with at most one repair per repeat. Set a new label if any output exists.

```powershell
.\controller.cmd doctor --profile challenge-2 --require-ready
foreach ($cap in 8192,16384,32768) {
    .\controller.cmd run Limits --profile challenge-2 --domain graphics --project CG-032 --budget $cap --plan
    if ($LASTEXITCODE -ne 0) { throw 'Study planning failed' }
}
```

Only execute authorized plans. Each cap applies to both initial and repair requests. The timeout is fixed at 900 seconds per request across the three conditions. Even the 8192 study has a separate protocol from normal scored runs, which use 300 seconds. Allow room in the actual context for the prompt and repair history. To cover one domain omit `--project`. To cover the whole pack omit both `--project` and `--domain`. Studies cannot use `--match`, `--confirmation` or `--smoke`.

After at least two conditions finish, compare them offline.

```powershell
$root = 'runs/v4/studies/challenge-2'
.\controller.cmd budget-report "$root/Limits-CG-032-8192" "$root/Limits-CG-032-16384" "$root/Limits-CG-032-32768" --out limits.json
```

Use a new JSON filename outside the inputs. The command verifies completion and requires the same model, quantization, runtime and hardware strings and the same protocol except for the token cap. Keep volatile measurements out of those strings. Matching unknown descriptions cannot establish equivalent hardware. Read per-project solves alongside truncations, request timeouts, repair outcomes and cost. A longer answer can still fail. These observations cannot enter a scored comparison. The independent camera-objective test in `controller/tests/test_geometry.py` checks the existing CG-032 fixtures without changing their scores.

## Matched runs across releases

Preview 5 verifies completed Preview 4 results and can export a [new offline dashboard](DASHBOARD.md) from matched folders. Use the original release to run a new model against those baselines. Keep the primary checkout on current main. If a separate Preview 4 worktree does not yet exist, fetch and create one in a fresh sibling directory.

```powershell
git fetch origin
git worktree add --detach ..\CodingTrials-preview4 b176da84573f4d9bbbae0952d339a792825a52df116f5f08b13babcef4c08df2
```

In that separate checkout verify its own Challenge 2 receipt or prepare it against the original Docker image. Verify the original reference directory with its launcher, then use an absolute path to the completed scored directory with `--match` on the plan. Require the exact reference protocol before execution. Preserve both worktrees and their outputs. Never change a manifest to force compatibility.
