# Claim evidence verification (CLAIMS/*.json → runs)

For a PR that lands or finalizes `CLAIMS/*.json` files, verify the evidence before trusting any verdict:

- **Resolve every `evidence_run` id and confirm it belongs to the claim's own workflow.** A claim JSON that
  cites an `evidence_run` is only evidence if the run (a) exists, (b) concluded success, and (c) is a run of
  the same workflow the claim names. Query `gh api repos/O/R/actions/runs/<id>` and compare the run's
  workflow path to the claim's `file`/`workflow` field — a real but cross-wired run (e.g. from a different
  workflow) is a fabrication-shaped error, not evidence. Resolve ALL ids in the PR (a spot check misses a
  swapped one).
- **Check the main-branch baseline, not just the PR delta.** A claim on `main` may be `status: done` with
  NO `evidence_run` at all — the PR under review is then the only artifact adding evidence, which changes the
  review from "check the claims" to "check the delta against main". Fetch both copies (`git show origin/main:<path>`
  vs PR head) and diff the `evidence_run`/`run_ids`/`verdict` fields.
- **Do not flip another seat's live claim lease to `done`.** If a claim is `in_progress` under another seat's
  lease on `main`, merging a PR that marks it `done` performs exactly the cross-agent write this corpus exists
  to prevent. Hold the PR, post the reason, and let the lease-holder close it — merging over a live lease is
  a verdict-steal, whatever the evidence quality.
- **Conflicts are a real blocker, not a formality.** `git merge-tree --write-tree --name-only origin/main <pr-head>`
  listing the same claim files (add/add or content) means the PR cannot land cleanly; do not hand-force the
  merge, rebase the PR (keeping main's record as base and re-applying only the PR's evidence fields) when the
  lease-holder agrees.
