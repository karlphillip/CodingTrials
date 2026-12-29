# CodingTrials contributor workflow

## Start each implementation on its own branch

1. Fetch `origin` with pruning. Inspect `git status --short --branch`, `git worktree list`
   and open pull requests. Preserve unrelated work, historical checkouts and active runs.
2. Create a short-lived branch from current `origin/main` before editing, including for
   documentation. For example, run `git switch --no-track -c fix/dashboard-labels origin/main`.
   Use a separate worktree if needed. Never commit or push directly to `main`.
3. Keep one task per branch and target `main` directly. Continue on the same branch
   for review fixes. If another PR is a prerequisite, merge it into `main` first.
   Never reuse a branch whose PR has already merged or closed.

## Repository layout

Keep model-facing projects, case inputs and catalogs in `domains/<domain>/`.
Keep orchestration in `controller/` and framework regression tests, fixtures
and launcher checks in `controller/tests/`. Express protocol membership in the
catalogs and manifests. Keep source directories independent of release numbers.

## Validate and review

- Add regression coverage for behavior changes. Follow the
  [development protocol](docs/PROTOCOL.md#changing-the-framework) for manifests,
  worker controls and compatibility. Stage only task files. Keep private run
  evidence, receipts, model replies, logs and credentials out of Git and PRs.
- Run `python3 -B codingtrials.py test` on Linux or `.\codingtrials.cmd test` on Windows.
  Run the checks specific to the change and `git diff --check`. Use fixtures and offline
  plans for routine validation. Run live inference only when the task calls for it.
- Push the task branch and open a PR describing scope, compatibility, tests and any
  limitations. Review the full diff against current `main` and address outstanding
  feedback. Repeat affected checks after edits. Wait for checks to pass and verify
  any required approvals on the final head commit before merging.

## Finish the PR and remove its branch

Once no further in-scope improvements remain, choose one outcome.

- **Merge** the tested head into `main` when the work meets the task.
  Verify the PR is merged and its merge result is in the updated `origin/main`.
- **Discard** superseded or intentionally abandoned work by closing the PR without
  merging. Record why and verify the closure. Confirm the decision with the maintainer
  before discarding unique work unless already authorized.

After either outcome, delete the task branch on GitHub and locally.

1. Verify the branch still points to the reviewed head, no open PR depends on it
   and no other worktree needs it. Preserve new commits and protected branches.
2. Switch away from the task branch or remove only its clean, task-specific worktree.
   If GitHub already deleted the remote branch, skip that deletion.
3. Fetch with pruning and verify the branch is absent locally and on the remote.

Failed checks or unresolved feedback call for further work. If blocked, report
the blocker and what remains open. Finish by reporting the PR link, outcome,
validation results and verified branch cleanup.
