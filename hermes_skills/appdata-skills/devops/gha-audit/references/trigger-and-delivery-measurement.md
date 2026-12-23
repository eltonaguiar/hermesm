# Measuring triggers, delivery and cost without fooling yourself

Every number in a CI audit is one of three things: an **ask** (what the YAML requests), a **delivery** (what GitHub ran),
or a **cap** (the most the API would return). Confusing them has produced the largest wrong claims in this work. Establish
which one you hold before writing a sentence.

## The runs API caps at 1,000 items and `total_count` lies

- `GET /repos/{o}/{r}/actions/runs` returns an empty page at page 11 — **1,000 results is the ceiling**, regardless of
  `per_page`. A 24 h window on a busy repo is larger than that, so a repo-wide total is *not enumerable this way*.
- `total_count` returned the identical value (2500) for `?per_page=1`, `?event=schedule`, and
  `?event=schedule&created=>=…`. The event filter is ignored and the count is a constant. Do not quote it.
- **Measure per workflow instead.** `GET /actions/workflows/{file}/runs?created=>=…&per_page=100` per workflow, 1–2 pages.
- **Exactly `per_page` results means a cap, not a count.** A workflow reported as "100 runs" when `per_page=100` has ≥100;
  fetch page 2 before believing it.

## Ask, delivery, and the denominator that makes them comparable

1. **Ask** = sum of the crons in the **live default-branch YAML**, never a stored corpus snapshot. A snapshot taken before a
   throttle can overstate an ask 25× (`100.1/day` published for a workflow whose live crons total `4.14/day`).
2. **Filter the census by the API's own `state` field.** `disabled_manually` files and `.yml.retired` files still carry a
   `schedule:` block that will never fire. Counting them inflates both the workflow count and the runs/day ask, and it puts
   phantoms at the top of the table (two `96/day` rows measured: one `disabled_manually`, one 404 / not in Actions).
3. **Delivery** is measured per workflow over a stated window, by `event`.

A census is an ask. Write "**332 active scheduled workflows ask ≈3,328 runs/day**" — never "they run 3,328/day".

## A 24 h window that spans a deploy is two regimes

Bucketing `schedule` runs by **hour** and by **fire minute** is what makes a throttle provable and prevents quoting a
blended figure:

| hours | runs/hour | regime |
|---|---|---|
| before the change | 7,7,7,7,8,7,7 | old `6-59/10` = 144/day |
| after the change | 2,2,2,2,2,3,… | new hourly crons ≈ 55/day |

The 24 h total blends both and must not be reported as the current rate. Also check the fire minutes against the declared
crons: minutes scattered across the whole hour while the YAML names three specific ones means the window straddles a
schedule change, not that GitHub is misfiring.

## Quote the trigger split before proposing a frequency cut

Group wall-minutes by `event` before advising anything about cron cadence:

- schedule ≈ 46%, `pull_request` ≈ 32%, `push` ≈ 18% of measured wall-minutes on this fleet — so cutting crons addresses
  less than half the cost, and the commit-driven half is invisible if you only look at `schedule:`.
- The single largest consumer was one workflow on `pull_request`, not a cron.

**Cost per PR** is countable: `GET /commits/{sha}/check-runs`, then resolve each `details_url` to its `actions/runs/{id}`.
That reveals the duplication a name-based view hides — the same check appearing twice because a workflow declares both
`push` and `pull_request` with identical `paths`, and three different workflows whose job is all named `guard` (so a red
`guard` does not say which one failed).

## Is a `paths:` filter capable of matching at all?

A filter that matches nothing is a trigger that can never fire. To test it correctly:

- **`fnmatch` has no `**` semantics.** `audit_trail/**/*.py` requires a literal `**` segment there and matches nothing —
  this produced 11 false findings before the matcher was rewritten. Convert globs to regex: `**/` → `(?:.*/)?`, `**` → `.*`,
  `*` → `[^/]*`, `?` → `[^/]`, and escape the rest.
- **A negation is not a path.** Entries beginning `!` are excludes; skip them rather than counting them as unmatched.
- **A filter naming a gitignored artifact can never fire.** A generated file cannot appear in a push diff: check
  `.gitignore` and confirm with the contents API (404 on the default branch) before calling the trigger live. Several
  workflows were carrying filters on generated JSON that was ignored **and** absent.

## Phantom runs: `failure` with zero jobs is not a broken workflow

A run whose `name` is its **file path**, whose job count is **0**, whose duration is **0 minutes**, and whose conclusion is
`failure` never started. Classify it `RUN_NOT_STARTED`, never RED.

- A `workflow_call`-only file can still accumulate these on every push across many branches, including the default one — a
  steady supply of red X's mixed into real failures, which is how a real failure gets ignored.
- Before acting: grep for `uses: .*<file>` under `.github/`. If the only match is the example inside the file's own header
  comment, nothing consumes it, and renaming it out of the loaded set (`*.yml.template`) stops the run records without
  deleting the documentation.
- State the limit of the diagnosis: the effect (N runs, N zero-job failures) is measured; *why* GitHub registers a run for a
  non-dispatchable file may not be. Say which of the two you established.
