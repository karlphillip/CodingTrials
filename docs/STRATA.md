# Using Strata with CodingTrials

For single-domain runs or the full v4 preview, use the [operator guide](V4-PROMPTS.md). For the original 64-project suite, use the [v3 prompts](V3-STRATA.md). This page covers the v2.1 tracks. Use the [v2.0 checkout](PROTOCOL.md#v21-compatibility) for older runs.

Strata can operate the launcher. The model being measured gets a separate fresh chat for each task. Keep previous answers, classroom examples and repository access out of those chats. Use one prompt at a time.

## First check on a new checkout

Leave `LEB_TRANSPORT` and `LEB_BASE_URL` unset for offline checks. The Windows
launcher forwards only configured options. Empty values use the same defaults as
absent ones. Use the actual current server port for model discovery and runs.

```text
Work in CodingTrials. Read the README and use its launcher for this machine.
Report the Git branch and commit, run doctor and test, and list the project tasks.
If an existing v2.1 run is available, verify it with report and show both scores.
Do not start inference, build an image, change network settings, edit tracked
files, or publish anything. Tell me which prerequisites are missing.
```

## Bring an existing v2.1 setup into the new checkout

```text
Use the CodingTrials launcher. Locate the original v2.1 checkout's checks/v2.1/worker.json
and the extracted baseline. If the choice is ambiguous, stop and list the options.
Use setup --reuse with that receipt, then doctor --require-ready and controls.
Check report, coverage and vision for the baseline without replay. Report the
worker ID, control counts, protocol ID, scores and any errors. Keep all evidence
local. Do not rebuild, replace an existing receipt, or request model responses.
```

## Plan the next model

The assistant operating the launcher can use any model. Only the model serving the
benchmark requests is scored. CodingTrials v2 does not send `reasoning_effort`.
The server controls reasoning. Record the active model engine and configured
effort in `--runtime`. If the effective API setting is unavailable, mark it unknown.
This label is metadata and does not change how the server generates answers.

```text
Use CodingTrials with the current local Strata API address. List the served models.
Check the active model engine, context and reasoning defaults from the running
server or its startup log. Report only those fields. Use the exact served ID,
confirmed context size, --quant and --runtime metadata. Plan a projects
run with a fresh label, --match pointing to the verified baseline folder, and
--plan. Show the planned command, protocol ID and any incompatibilities.
Stop before inference. Do not change settings to force a match.
```

## Run only after deciding to benchmark

```text
Repeat the approved plan. If it still matches, run it once without --plan.
Compare the completed run to the baseline using compare with a fresh local HTML
path. Summarize first-attempt and assisted scores by domain, task disagreements,
repairs, timeouts and generation time. Report the evidence paths. Leave all
responses, receipts and reports on this machine. Do not push results to GitHub.
```

The setup and verification prompts never need a model endpoint. A planned run uses the controller's local transport. If connectivity fails, report the error and the configured endpoint without credentials. Never open a network listener to work around it.
