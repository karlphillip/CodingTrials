# Strata prompts for CodingTrials v3

These prompts reproduce the v3 protocol. For single-domain runs and the v4 preview, [use the new operator guide](V4-PROMPTS.md).

Use these in order, one stage at a time. The launcher handles platform selection. Keep the benchmark model separate from the operator session. Each scored prompt goes through the local chat API with no workspace tools.

## 1. Check the laptop without inference

```text
Work in my existing CodingTrials checkout. Record its branch and status.
Use the v3 commands on main or the pinned revision for the run being
reproduced. Preserve local changes and report the full commit ID.

Use the repository launcher, letting it pick the platform and transport.
Run test, v3 list, v3 setup --jobs 2, then v3 doctor --require-ready.
Use the installed worker. Do not rebuild it or replace the v2 receipt.
Stop on any error. Verify that the v2 doctor still reports 40 controls.

Find the current Strata loopback endpoint. Use models to record the exact
loaded model ID and actual context. Record the quantization, engine, GPU,
power mode, confirmed reasoning effort and drafting. Mark unknowns explicitly.
Do not change settings or inspect answers, targets or reference code.

Plan only a v3 smoke run with a fresh model-specific label and those actual
settings. Require --smoke --plan. Report the protocol ID, transport, task and
request counts, both control counts and git status. No chat completions,
proxy, pushes or changes to tracked files.
```

## 2. Smoke test and full plan

```text
Use the same verified CodingTrials v3 checkout, worker and model. Confirm
that model ID, context, settings and smoke plan protocol are unchanged.
Run the planned --smoke command exactly once without --plan. Verify it
with v3 report. Report failures including any format errors, request time,
tokens and GPU sample count. Do not fix responses or rerun failed tasks.

If infrastructure is healthy, plan a full v3 run with a fresh label and the
same metadata using --plan without --smoke. Report the full protocol ID,
exact command excluding secrets, task count, trials and generation budgets.
Stop before full inference. Leave the repository and server settings alone.
```

## 3. First full baseline

In a second terminal run `codingtrials.cmd v3 status --watch` to [monitor progress](V3.md#monitor-a-run) without asking the model for updates. On PowerShell use `.\codingtrials.cmd`. Linux users can run `python3 -B codingtrials.py v3 status --watch`.

```text
Verify that the last full v3 plan still matches the approved model, context,
metadata and protocol. Use that exact command, removing only --plan.
Run once. Avoid concurrent inference or manual intervention. If interrupted,
preserve all evidence and report the last completed trial and resume command.
After completion run v3 report on the resulting folder. Report the completion
digest, direct and assisted scores by domain, reliable projects, stress
retention, repairs, hidden misses after development passes, active time,
request time, throughput, sampled peak VRAM and private archive path.
Do not push, tune, change tracked files or rerun individual answers.
```

## 4. Matched challenger

```text
Use the same checkout and worker. Identify the newly selected local model
and record its actual settings. Locate my verified first full v3 baseline.
Plan a fresh full run using v3 run with --match pointing to that extracted
baseline folder and --plan. Require identical protocol IDs. Stop on any
mismatch and report it. Never substitute the earlier model's settings.

If compatible, run that command once without --plan. Verify both folders
with v3 report and run v3 compare with the baseline first and challenger
second. Save a fresh paired HTML outside both folders. Report the paired
score differences and intervals, task disagreements, reliability, stress
retention, repairs, request and active times, throughput, memory coverage,
completion digests and private artifact paths. Leave all settings unchanged.
No pushes or manual retries.
```
