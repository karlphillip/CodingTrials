# CodingTrials v4 Challenge

For the four-domain collection use [Challenge 2](CHALLENGE-2.md). This guide covers the original eight projects. After upgrading to preview.4, prepare a fresh receipt for this profile before new runs. Completed preview.3 evidence remains readable without setup.

This opt-in pilot contains four C++ engineering and four 3D graphics projects. All eight use C++20. They exercise the proposed Expert slots from the v4 design. **Challenge is a provisional label.** No success rate on a local or frontier model is implied. The default preview retains the original Intermediate, Advanced and Expert projects.

## Use a coding agent

Paste one request into Strata or another coding agent with terminal access to the checkout.

```text
Follow docs/CHALLENGE.md. Check my existing worker and prepare the Challenge
controls if necessary. Plan the two-project smoke test with my loaded model.
Show the verified plan and stop before generating any answers.
```

```text
Follow docs/CHALLENGE.md. Prepare the Challenge controls and run the
two-project Challenge smoke test once with my loaded model. Verify the
report, open the dashboard and stop. No scored run.
```

```text
Follow docs/CHALLENGE.md. Run one scored Challenge benchmark across both
domains with my loaded model. Use three repeats. Verify the report, give
me the two domain scores and repair counts, and open the offline dashboard.
```

Replace “across both domains” with “for C++ only” or “for Graphics only” for a focused score. For a second model, add “Match my previous Challenge folder FOLDER_A. Stop on any protocol mismatch and open the comparison dashboard on completion.”

## Operator instructions

1. Follow [the checkout and launcher instructions](V4-PROMPTS.md#1-find-the-checkout-and-launchers). Use automatic platform and transport selection. Protect existing runs, code and model settings. Keep prompts, source trees, solutions, grader inputs and raw answers out of the operator chat.
2. Use the v4 launcher for `doctor --profile challenge`. If a matching receipt is missing, use `setup --profile challenge --jobs 2` on the existing worker. This verifies all eight projects and writes a separate image-bound receipt under `checks/challenge/`. It requires no v3 receipt. For an explicitly authorized fresh installation, first use the [shared worker setup](../README.md#prepare-the-worker-once). Stop on an image or receipt mismatch. Require `doctor --profile challenge --require-ready` to report eight verified projects.
3. Identify the actual loaded model, loopback URL, context and runtime settings as in [the model discovery steps](V4-PROMPTS.md#2-check-the-worker-and-identify-the-model). Use the existing model launcher for discovery. Do not change server settings. The examples below assume the real values are supplied through the usual `LEB_*` environment or matching run arguments.
4. Choose a new label. Verify any explicitly requested match target with `report FOLDER_A` and add `--match FOLDER_A` to the plan. Require the exact protocol ID, selected scope, `pack` of `challenge-1`, expected budgets and zero sent requests. Stop after the plan for a planning request. For execution remove only `--plan` and launch once. Never promote a smoke run into a full run automatically.
5. Follow [progress and results](V4-PROMPTS.md#progress-and-results). For a requested resume keep `--profile challenge`, domain, label, all settings and any `--smoke` or `--confirmation` flag. Add `--resume --plan` and check against the original manifest first. Preserve partial evidence and report interruptions. For completed runs give the verified report, counts, paths, and any missing telemetry.

## Manual commands

Use PowerShell at the repository root. On Linux replace `.\controller.cmd` with `python3 -B -m controller`. Listing works without Docker or a model. Planning never calls the model.

```powershell
.\controller.cmd list --profile challenge
.\controller.cmd setup --profile challenge --jobs 2
.\controller.cmd doctor --profile challenge --require-ready
.\controller.cmd run Pilot --profile challenge --smoke --plan
.\controller.cmd run CppA --profile challenge --domain cpp --plan
.\controller.cmd run BothA --profile challenge --plan
```

| Mode | Projects | Repeats | Requests |
| --- | ---: | ---: | ---: |
| Smoke, one domain | 1 | 1 | 1–2 |
| Smoke, both | 2 | 1 | 2–4 |
| Scored, one domain | 4 | 3 | 12–24 |
| Scored, both | 8 | 3 | 24–48 |
| Confirmation, one domain | 4 | 5 | 20–40 |
| Confirmation, both | 8 | 5 | 40–80 |

Use `--domain cpp` or `--domain graphics`. Omitting the flag selects both. Smoke uses CP-008 and CG-008 and is unranked. Add `--confirmation` only for an explicitly requested five-repeat study. Three- and five-repeat protocols are separate. A single-domain schedule preserves the order of the same projects in the full run.

Each project has four development cases, fourteen additional withheld cases and ten stress cases. The controller requests one repair only on development failure and commits its selection before withheld grading. Each trial requires all 28 cases in release and checked builds. Scores weight projects equally inside each domain and average the selected domains. One project accounts for 25% of a focused score. Repeats measure consistency on the same task.

Results go to `runs/v4/challenge/<label>-<domain>-projects/` with `-smoke` or `-confirmation` replacing `-projects` for those modes. Reports, JSON evidence, private ZIP, recovery and matched [dashboards](DASHBOARD.md) use the existing v4 workflow. A Challenge score cannot be pooled with preview scores.

## What the tasks measure

| ID | Engineering problem | What the check observes |
| --- | --- | --- |
| CP-008 | Callback retirement while a reader holds a snapshot | A gated interleaving, reentrant edits, invocation order and lifetime |
| CP-016 | Move-only callbacks crossing allocator boundaries | Small and over-aligned objects, interface constraints, failed transfers, retry and cleanup |
| CP-024 | Relocatable CMake component package | Actual static and shared installs moved to a new prefix, version checks, transitive linking and independent two-file consumers |
| CP-032 | Batch replacement under allocation or construction failure | Original view, cleanup order, lifetime counters and retry |
| CG-008 | Camera motion under nested origin changes | Fraction-based projections and ten paired trajectories shifted by large origins |
| CG-016 | Mesh simplification on thin shells | Directed edits, incidence, winding, seam groups and final connectivity |
| CG-024 | Mixed discrete and continuous lighting | Visibility, power weights, probability measures and finite results over extreme densities |
| CG-032 | Camera inverse kinematics with mechanical stops | Global distance minima, branch continuity, singular configurations and oriented tooling |

Each project has a reference, a second valid implementation, a broken starter and three additional faults. Setup requires both positive controls to pass, each starter to fail in all partitions while retaining a withheld regression, and every extra fault to fail a withheld check. The two build modes must agree on every failing case. A compile error or crash invalidates a control. The checked build uses ASan and UBSan. The callback schedule exercises specific interleavings. It does not prove race freedom.

For maintainer diagnostics, `native-controls --profile challenge` runs only bundled fixtures and writes no receipt. It requires a Linux C++20 compiler, sanitizers, CMake 3.25+ and Ninja. Model submissions always require the restricted Docker worker. As with the existing suite, use a disposable machine for untrusted code. Fixtures are in the public repository. Withheld means excluded from feedback, so keep the tested model isolated from the checkout.

## Calibrate difficulty offline

Supply at least two verified, matching, non-smoke result directories with different served model IDs. The command also accepts matched historical v3 or preview runs. It reads saved evidence without replay or model calls.

```powershell
.\controller.cmd calibrate runs/v4/challenge/BothA-all-projects runs/v4/challenge/BothB-all-projects --out runs/v4/challenge/review.json
```

Choose an unused JSON path outside all input directories or omit `--out` for standard output. In each project row, `by_model` follows the top-level `models` order. `totals` counts projects with each flag. Flags can overlap and absent totals mean zero.

- `direct_perfect` and `assisted_perfect` require every model to pass every repeat at the indicated stage. `screen_only` marks perfect first attempts without sufficient confirmation.
- `review_for_saturation` requires at least three distinct served IDs and five perfect first attempts per ID. Check that they represent independent families and inspect runtime differences. Several quantizations of a single model cannot establish broad saturation.
- `audit_task` flags a project with zero assisted passes across all supplied runs. Review ambiguity, correctness, grading and resource limits.
- `direct_budget` and `assisted_budget` flag selected submissions that were truncated or hit generation timeouts. These failures still count in the score.

Pilot with both local configurations and at least three frontier families when available under the same controller settings. Keep tool-using agent studies separate. Review tasks individually before moving any into a future scored pack. Keep some stable easier projects as regression checks. Never relabel existing results or tune the grading rules on the contenders during a study.
