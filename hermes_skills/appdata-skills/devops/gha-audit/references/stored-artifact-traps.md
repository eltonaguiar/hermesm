# Stored-artifact traps: five ways a measured answer goes wrong

Every one of these produced a confident wrong answer that had to be retracted mid-audit. They share one shape: the
input looked authoritative (a stored field, a timestamp pair, a substring hit, a diff in memory) and was not.

## 1. The denominator: the live API is the population, stored fields are not

- **A corpus row's stored `workflow_state` drifts BOTH ways.** It flagged a workflow `disabled_manually` that had
  12 completed runs in the window being measured, and it marked other rows `active` that no longer existed. Neither
  "all rows" nor "stored-active rows" is the live population.
- **Residue rows inflate any rate computed from stored YAML.** Reading every stored `workflow.yml` and summing its
  crons gave 4,017 runs/day; the API reported **0 runs** for at least one row contributing 96/day (a `.retired` file).
  Filtering on the stored state gave 3,500; the live API said 3,524 over 389 active of 440 total.

```bash
# page until short: the only honest population count
gh api "/repos/{o}/{r}/actions/workflows?per_page=100&page=N" --jq '.workflows[]|.state' | sort | uniq -c
```

State the triple (active / disabled / not-in-Actions) with a timestamp. A workflow can be re-enabled between your
count and your conclusion.

## 2. Timeline fields: `run_started_at` is not when the job started

A run that **queued** reports `created_at == run_started_at` — both are set at creation — and the queue delay appears
only in `job.started_at`. A run read this way looked 51 minutes into a step whose baseline is 29-33; the real figure
was 10 minutes after a 40-minute wait behind another run.

| what you want | where to read it |
|---|---|
| when execution actually began | `job.started_at` (or the first step's `started_at`) |
| how long it waited | `job.started_at - created_at` |
| a run that never started | `conclusion: failure` **and** `jobs.total_count == 0` |

`run_started_at == created_at` corroborates **nothing** on its own. It is equal for a queued run and for a
never-started one. Use the empty `jobs` array for the latter, never the timestamp equality.

Corollary for serialised workflows (`cancel-in-progress: false`, `queue: max`/`queue: max`-less serialisation): a
dispatch run occupies the group for its **full** duration and pushes the next cron back by that much. Dispatch a
validation run *after* a scheduled one finishes, not just before one.

## 3. Reading the stored copy: substring, truncation, and container type

- **Two copies of the same artifact is the default failure mode, not an edge case.** Measured: every slug had both
  `latest/workflow.yml` (maintained by the refresh tool) and a legacy root `workflow.yml` (maintained by nothing);
  **298 of 443 differed**, and the page's own purpose data was being built from the stale root copy while the
  freshness gate reported "421 current / 0 stale" about the other one. When a gate can pass while the artifact it
  certifies is stale, check whether a second copy exists. Fix the reader, then ratchet the divergence count so it
  cannot grow silently.
- **A substring check cannot tell a live key from a comment about its removal.** `'queue: max' in file_text`
  returned True for two workflows that had deliberately removed it — the phrase survived in the explanatory
  comments. Parse the block (or match `^\s*queue:`), and print the block when a config claim matters.
- **A truncating print can manufacture a defect.** Slicing a diagnostic line to `[:120]` cut off a YAML
  expression's closing braces and made a valid file look like a CI-breaking syntax error. Slice for readability,
  then re-read the raw line before reporting a syntax error — never report one from a `[:N]` view.
- **A dict iterated as a list prints its keys.** A loop that printed `pnl_integrity`, `won_pnl_contradiction`, …
  read as "bare strings, detail dropped"; it was a dict of checks and the loop was over its keys. `d[k][0]` raising
  `KeyError: 0` is the tell. Check the type before concluding fields are missing.
- **A missing file read as "clean".** A scan that opens `WORKFLOWS/<slug>/workflow.yml` and gets `""` finds no
  write patterns and reports "0 workflows can write" — a vacuous pass on an empty string, for the one workflow that
  does write. Assert the file exists, fall back to the API, and report missing as **UNKNOWN**, never as clean.

## 4. Shallow clones and attribution

- `git log -1 --format=%cI <ref> -- <path>` on a **shallow** clone returns the *boundary* commit for every file it
  did not observe changing, so all files appear to change at the same instant and any "changed after the run" gate
  reports a fleet-wide revert that never happened. Check `git rev-parse --is-shallow-repository` first; refuse, or
  store boundary hits as `null` and treat them as unknown.
- **Which commit supplied this code path?** Do not answer from memory or from merge order. `pulls/{n}/files` shows
  which patch actually contains a string: a summary guard attributed to the follow-up PR was in the original one,
  so a "validated" claim rested on a run from before the follow-up existed. One call settles it.

## 5. A gate that is present, correct, and switched off

A quality floor can exist, be unit-correct, and never execute because it is wrapped in an env default:

```python
and os.environ.get("PER_ASSET_QUALITY_ACTIVE_PERMISSIVE", "1") == "0"   # default '1' -> floor never runs
```

Reading the rule finds the logic; reading the **default** finds that it is dead. When a defect "should" have been
caught by a gate, grep the gate's own env reads before writing up a logic bug — and check the units on both sides
(`_ratio()` dividing a 38.4 percent value by 100 was correct; the strategy was simply never evaluated). Report the
switch and its documented cost as the decision, not a code fix.

## 6. The same precondition applies to secrets

Replacing a literal credential with `${{ secrets.X }}` has a precondition: **X exists**. Verify from a log where X
is already referenced — GitHub renders a set secret as `***` and an unset one as an empty value — plus the
symptom in the request (`...&key='`). Merging the replacement before the secret exists converts working calls into
empty-key failures, and the fix is to set the secret, not to revert (reverting re-publishes the credential).
