# Evaluation protocol

## v2.1 compatibility

Version 2.1 widens size and offset arithmetic in the cp11 and cv14 projects.
Two prompts change, including the locked frame consumer. Use fresh matched
baselines for v2.1. Run `codingtrials.cmd setup` (or `./codingtrials.sh setup`)
to verify the controls and create `checks/v2.1/worker.json`. This leaves the
v2.0 receipt at `checks/worker.json` intact. The Docker worker is unchanged.

Keep v2.0 results with their original checkout, receipt and image. If you need
the prior source, use `git worktree add --detach ../CodingTrials-v2.0 b99a98f7cfecdfe396aab2f6ca35d65f1907be7f324efad1daa8227096622b5b`.
Run v2.0 reports, supplemental diagnostics and resumes there. Keep each run
and receipt with its matching version. The v3 and v4 projects, worker and
evaluation identities are unchanged. Challenge 4 also retains its original
source fingerprint, so existing two-round runs remain compatible.

## What counts as a solve

The default track has four independent projects per domain. For each task the benchmark sends the issue, examples, locked consumer and current implementation in a fresh conversation. The response replaces only the listed editable files. Use `codingtrials.cmd prompt cp11` to inspect one such request.

1. Grade the first response on the development partition. A project has four development cases, including two examples in the prompt.
2. On development failure allow one repair with feedback. Accept the revision only if it passes all development cases. An initial development pass ends generation for that task.
3. Save the choice and its source digest before withholding any further feedback. Grade the initial and selected sources on the remaining cases. Each project has 20 of these.
4. Award one solve only for passing every case and required build. C++ must pass optimized and checked builds, including address and undefined behavior sanitizers. Track fixed and preserved cases separately for diagnosis.

The **direct** score measures the first response. The **assisted** score measures the submission selected above. The score is the mean of the four domain solve rates. Cases do not add fractional task credit. A first response that passes development and fails a withheld case receives no repair.

Use `compare A B` to see B minus A, the paired task outcomes, a within-domain paired bootstrap interval and an exact McNemar test for one trial. With only 16 projects, always inspect disagreements. A narrow or zero-width interval with few disagreements can give false confidence.

## Comparable runs

The standard launcher fixes seed 20261221, temperature 0, one trial, an 8,192-token output limit, a 300-second timeout and conditional repair. The seed fixes cases and ordering. The inference server may still produce different outputs.

- `--match` verifies the earlier completed run and compares the full protocol ID before sending a request. This includes the track, task definitions, controls, worker image ID, evaluator digest, Python patch version, context setting, transport and budgets.
- The model ID, quantization, runtime, hardware and endpoint are metadata. Check them separately. Verify actual server settings, including the context window. The launcher can only record the context size you provide. A value of zero means unknown.
- For a speed comparison use the same hardware and power mode. Report total request time and interruptions. If the active and wall clocks disagree, preserve both readings. Avoid interpreting them as a precise throughput measurement.
- A fresh Docker build can produce a new image ID because packages change. Keep the original image, receipt and completed run together. When an original environment is unavailable, create fresh baselines for both models under one verified configuration.
- The advanced v2 controller is `lab.py`. The archived v1 function pilot is `leb.py`. Their results belong to different protocols. Use the public launcher for standard v2 runs.

## Extra coverage

The supplemental suites exercise the **same saved submissions** on new cases. Coverage contains 128 inputs across the 16 projects, with a matching faulty control for each project. Vision adds six mask-ordering probes and six depth-registration probes. These post-hoc diagnostics never update the official score.

Without `--replay`, `coverage` and `vision` validate run integrity, the installed control receipt and probe construction. Replaying requires the exact original Docker image. Give each replay a new path in an existing directory outside the checkout and saved run. The following Windows examples write to the checkout's parent.

```bat
codingtrials.cmd coverage runs/A-projects --replay --out ../A-coverage.json
codingtrials.cmd coverage runs/B-projects --replay --out ../B-coverage.json
codingtrials.cmd compare-coverage ../A-coverage.json ../B-coverage.json
codingtrials.cmd vision runs/A-projects --replay --out ../A-vision-audit.json
```

## Changing the framework

Keep protocol-preserving workflow improvements in the launcher, tools, supplements and tests. The release fingerprint covers `lab.py`, `engineering/`, `bench/`, `projects/`, `worker/` and `labworker/`. The Git attributes keep LF newlines on Windows. The source manifest covers runtime files and `controller/tests/`, excluding local receipts and results. Controller tests are excluded from evaluation identities. The domain case files are included.

1. Branch from the current main commit. Add a test and implement the change.
2. Run `python3 -B tools/manifest.py` from the Linux controller and review the checksum changes. The generator refuses changes to the frozen v2 evaluator.
3. Run `test`, `setup`, `doctor --require-ready` and `controls` through the public launcher. These use authored controls or fixtures. No live model is needed.
4. Open a pull request with the scope, tests and compatibility impact. A change to scoring, prompts or task cases needs an explicitly versioned protocol and fresh matched runs.

Digests catch accidental changes. They do not authenticate the author of an archive. Only import receipts and replay archives from trusted sources.

## Refreshing dependencies

The worker recipes are part of the frozen evaluator. The supported build path substitutes
the single pinned base from [tools/docker/Dockerfile](../tools/docker/Dockerfile) for their
first line in memory. Use `python3 -B -m tools.build_worker` for a fresh controller or add
`--pilot` for the archived v1 worker. Existing tags are preserved. For a base update,
verify the upstream multi-platform digest, regenerate `SHA256SUMS`, review the diff and
validate the controls in a fresh Docker environment. Debian packages still come from
the configured repositories at build time. The image ID remains part of every comparison.

For the optional viewer, review the direct constraints in `requirements-monitor.in`.
Refresh the lock with the command in `requirements-monitor.txt` and review all transitive
changes. In a clean virtual environment, install with the README command, run
`python -m pip check` and run the viewer tests with
`python -B -m unittest controller.tests.test_live`. The supported install requires wheels.

## Scope

This suite measures functional behavior of text-based code submissions. It does not measure autonomous tool use, visual perception from images, GPU speed, interactive rendering, or general coding ability across all repositories. Public tasks can be learned. Reserve fresh task families for evaluations after tuning.
