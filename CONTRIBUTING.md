# Contributing to CodingTrials

We welcome reproducible bug reports, improvements to the controller and new
engineering challenges. For security concerns, use [private reporting](SECURITY.md).
Please follow the [code of conduct](CODE_OF_CONDUCT.md).

## Propose a change

1. Check existing issues and pull requests. For a new challenge or a scoring change,
   describe the defect, acceptance criteria and expected impact on existing scores first.
2. Fork CodingTrials and create a short-lived branch from the latest upstream `main`.
   Keep one change per pull request. Write access to the upstream repository is unnecessary.
3. Put challenge code and catalogs in `domains/<domain>/`, controller code in
   `controller/` and regression tests in `controller/tests/`. See the
   [repository map](domains/README.md) and [evaluation protocol](docs/PROTOCOL.md).

## Protect benchmark comparisons

Include a test that demonstrates the defect. For a new challenge, provide a failing
starter, a passing reference, deterministic cases and an explanation of what distinguishes
them. Use synthetic data you have permission to publish. Keep model-visible inputs
separate from grading data. Call out any changes to prompts, budgets, cases, scoring,
worker images or receipt compatibility.

The frozen evaluator and existing evidence must remain verifiable. Changes to evaluated
behavior need a versioned protocol and fresh comparisons. Never edit a stored result,
receipt or compatibility mapping just to make a check pass.

## Validate the change

Run the following from the checkout root on Linux or WSL with Python 3.11+ and
a C++20 compiler with sanitizer support. Regenerate the manifest when tracked runtime
or test files change and inspect the resulting diff.

```sh
python3 -B tools/manifest.py
git diff -- SHA256SUMS
python3 -B codingtrials.py test
git diff --check
```

For worker or evaluation changes, follow the [control checks](docs/PROTOCOL.md#changing-the-framework).
Use fixtures and offline plans for routine validation. Report any checks you could not run.
Never upload private run archives, receipts, model replies, credentials or raw machine logs.

## Open a pull request

Target `main`, explain the change and include the commands and outcomes. Mark
AI-assisted changes you have reviewed and tested. External workflow runs wait for
maintainer approval. Respond to feedback on the same branch and rerun affected checks
after changes. The maintainer reviews the final revision and controls merges. Passing CI
alone does not authorize a merge. Coding agents must also follow [AGENTS.md](AGENTS.md).
