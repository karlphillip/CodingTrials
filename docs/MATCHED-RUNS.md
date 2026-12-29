# Compare local models with a coding agent

Use one prompt at a time in the checkout that contains `controller.cmd` or `controller.sh`. The first prompt only reads completed runs and writes a new comparison. The others cover a separate set of new measurements. Each model needs a fresh result under the same protocol.

## Refresh an existing comparison offline

```text
Use the CodingTrials controller dashboard command on the three completed
scored folders I identify, in the order I give you. Verify each report
and require identical protocols. Write a new HTML file and its JSON
sidecar outside the evidence folders. Never overwrite. Open the HTML.
Check that A, B and C appear across the charts. Compare the last two
models after policy, including project wins, ties, losses, interval and
rank sensitivity. Leave every checkout and existing file untouched.
No model requests, worker execution, credentials or benchmark retries.
```

## Start a new seeded comparison

Load the desired model and use the supported local gateway. Provide its exact served model ID and context with the prompt. When comparing later models, include the path to the first **scored** run and the matching instruction below.

```text
Use the current CodingTrials checkout. Read README.md and docs/DASHBOARD.md.
Preserve private files and other worktrees. Require clean tracked files,
no active controller and a working Docker worker. Run the framework tests.
Use the documented platform launcher with automatic transport. Verify
the supported Desktop gateway with inspect, the expected loaded model
and context. Avoid internal engine ports and credential searches. Stop
on an authentication or infrastructure error. Record actual metadata,
including quantization, engine, hardware and power. Leave settings alone.

Use --profile challenge-3 --domain all --seed-policy distinct --gpu auto
--telemetry for both plans. Require doctor --profile challenge-3
--require-ready with 20 controls. Use a fresh label and unused paths.
For each plan require zero requests, the exact model and context,
generation_seeds.mode distinct, a schedule digest and device telemetry.
Run the unranked smoke with --smoke once after checking its --plan shows
four projects, one repeat and 4/4 request budgets. Verify the report.
Stop on broken infrastructure or seed rejection. Preserve model failures.

Then plan the scored run without --smoke. Check for 20 projects,
three repeats and 60 direct plus at most 60 repair requests. Run once
by removing only --plan. If the tool backgrounds it, follow the same job.
Never retry or resume automatically. Verify the final report and archive.
Report the protocol ID, schedule digest, completion digest, paths, scores,
reliable projects, repair outcomes, repetition, resource usage and seed
coverage. Distinguish requested seeds from provider-reported values.
Do not disclose prompts, submissions, hidden cases or secrets.
```

For the second and subsequent models append the following instruction, replacing `FOLDER`.

```text
Verify FOLDER first. Add --match FOLDER to the scored plan and scored
execution only. Require the exact same scored protocol ID and generation
schedule digest as FOLDER. Stop on any mismatch. Report the paired gaps,
intervals, wins, ties, losses and ranking sensitivity for both stages.
```

Generate a single combined dashboard with all matched folders after the final model. Automatic `--match` exports compare one pair.

The one-repeat smoke checks integration. Use the scored repeats to examine response diversity. Keep unranked [generation budget studies](PREVIEW-5.md#study-generation-limits-separately) separate.
