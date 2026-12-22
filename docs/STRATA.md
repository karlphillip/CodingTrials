# Using Strata with CodingTrials

Strata can operate the launcher. The model being measured gets a separate fresh chat for each task. Keep previous answers, classroom examples and repository access out of those chats. Use one prompt at a time.

## First check on a new checkout

```text
Work in CodingTrials. Read the README and use its launcher for this machine.
Report the Git branch and commit, run doctor and test, and list the project tasks.
If an existing v2 run is available, verify it with report and show both scores.
Do not start inference, build an image, change network settings, edit tracked
files, or publish anything. Tell me which prerequisites are missing.
```

## Bring an existing v2 setup into the new checkout

```text
Use the CodingTrials launcher. Locate the original v2 checkout's checks/worker.json
and the extracted baseline. If the choice is ambiguous, stop and list the options.
Use setup --reuse with that receipt, then doctor --require-ready and controls.
Check report, coverage and vision for the baseline without replay. Report the
worker ID, control counts, protocol ID, scores and any errors. Keep all evidence
local. Do not rebuild, replace an existing receipt, or request model responses.
```

## Plan the next model

```text
Use CodingTrials with the current local Strata API address. List the served models.
Use the exact selected model ID and its confirmed context size. Plan a projects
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
