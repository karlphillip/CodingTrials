# CodingTrials v4 Challenge 2

Use `--profile challenge-2` for four equally weighted domains. This separate collection adds 12 projects and retains the four graphics projects from [Challenge 1](CHALLENGE.md) as anchors. Count those graphics projects once when describing coverage. No Challenge pack has a certified difficulty level. The default preview still covers 64 projects at three difficulty levels.

For an existing Preview 4 comparison use [a separate checkout](PREVIEW-5.md#matched-runs-across-releases). [Challenge 3](PREVIEW-5.md) adds one project per domain under its own protocol.

## Start with a coding agent

```text
Follow docs/CHALLENGE-2.md in CodingTrials. Use the existing Docker worker
and automatic transport. Prepare missing Challenge 2 controls and run one
unranked four-domain smoke test with the currently loaded model. Verify the
report, open the dashboard and stop. No scored run or settings changes.
```

```text
Follow docs/CHALLENGE-2.md. Run one scored Challenge 2 benchmark across all
four domains with the loaded model and three repeats. Verify completion,
open the dashboard and summarize direct and assisted scores, budget misses,
identical replies, repair outcomes and efficiency. Preserve existing runs.
```

For a focused run replace “across all four domains” with “for Vision only” or another domain. For a comparison add “Match the verified Challenge 2 folder FOLDER_A. Stop if incompatible.” For a plan only, replace the execution request with “Show the plan and stop before inference.”

## Operator instructions

1. Follow [the launcher guide](V4-PROMPTS.md#1-find-the-checkout-and-launchers) for checkout, privacy and platform selection. Use the v4 launcher from the repository root. Check for an active controller and existing output before launching. Protect existing runs. Do not edit the checkout, settings or network configuration.
2. Run `doctor --profile challenge-2`. If the shared Docker worker exists but this pack has no matching receipt, run `setup --profile challenge-2 --jobs 2` once. Require `doctor --profile challenge-2 --require-ready` to show 16 controls and no issues. A fresh worker needs the [one-time setup](../README.md#prepare-the-worker-once). Keep the original receipts. A new validator revision can require fresh controls for either pack.
3. Follow [model discovery](V4-PROMPTS.md#2-check-the-worker-and-identify-the-model). For Strata use the current Desktop API gateway. Record the exact served ID, context, quantization and observed runtime and hardware settings. Keep unknown values explicit. Use a fresh label. For a match, first verify the reference with `report FOLDER_A` and include `--match FOLDER_A` on the plan.
4. Require the exact requested profile, domain, context, repeats, fresh folder and ZIP, zero requests sent and budgets below. The pack is `challenge-2`. A planning request ends here. For an authorized execution remove only `--plan` and run once. Follow the [progress and results instructions](V4-PROMPTS.md#progress-and-results). Do not automatically retry, resume, or promote smoke results.
5. Verify the completed folder with `report FOLDER`. Report completion digest and locations of the HTML, JSON and private archive. For a matched run also report the comparison paths. Keep generated answers and test data private.

| Mode | Projects | Repeats | Direct requests | Maximum repairs |
| --- | ---: | ---: | ---: | ---: |
| Smoke, all | 4 | 1 | 4 | 4 |
| Smoke, one domain | 1 | 1 | 1 | 1 |
| Scored, all | 16 | 3 | 48 | 48 |
| Scored, one domain | 4 | 3 | 12 | 12 |
| Confirmation, all | 16 | 5 | 80 | 80 |
| Confirmation, one domain | 4 | 5 | 20 | 20 |

## Manual example

PowerShell examples assume the current model settings are supplied via the usual `LEB_*` environment or matching CLI arguments. On Linux replace `.\controller.cmd` with `python3 -B -m controller`.

```powershell
.\controller.cmd list --profile challenge-2
.\controller.cmd setup --profile challenge-2 --jobs 2
.\controller.cmd doctor --profile challenge-2 --require-ready
.\controller.cmd run Pilot --profile challenge-2 --smoke --plan
.\controller.cmd run ModelA --profile challenge-2 --plan
.\controller.cmd run ModelB --profile challenge-2 --domain cpp --confirmation --plan
```

New runs live under `runs/v4/challenge-2/`. Three-repeat runs, five-repeat confirmations, different domains and different packs have different protocols. Use [offline dashboard export](DASHBOARD.md) to inspect existing data. Earlier releases remain readable. Finish an interrupted run with its original revision.

## Project contracts

| Domain | Projects |
| --- | --- |
| Python | Late events and watermarking, leases with pending renewals, overlapping range migrations, recovery of escaped frames split across chunks |
| C++20 | Modular packet resequencing, aligned pinned arena allocation, periodic transport routing, durable nested transaction recovery |
| Computer vision | Components in pitched images, globally optimal gated association, exact depth reprojection, stitching seams with turning costs |
| Graphics | Nested origins, mesh topology, lighting estimators, camera joint limits |

The four new C++ projects link two editable translation units through a fixed header and CMake target. The locked consumer checks policy behavior separately from replay. The Vision tasks use numeric inputs and ask for Python code. No camera, image upload or multimodal endpoint is required.

Each project has 4 development, 14 withheld and 10 stress cases. Both bundled solutions must pass. The starter must fail in each partition while preserving a withheld regression. Three additional faulty implementations must each fail withheld checks. C++ release and checked builds must agree. These checks cover known defects. They cannot establish general model difficulty or eliminate every possible shortcut.
