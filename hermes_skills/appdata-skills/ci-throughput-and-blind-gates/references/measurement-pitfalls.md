# Counting traps in artifact/CI audits

Each of these produced a wrong number that was caught only by a second look. Check them before
publishing a count.

## Bucketing null/unknown values

`{"success": "s", "failure": "f"}.get(conclusion, "f")` silently counts *unresolved* rows as
failures: a run still in progress has `conclusion: null`. Then the per-group tally disagrees with the
run-level `Counter` by exactly the number of unresolved rows — which is the tell.

Rule: give unknown its own bucket, and assert `sum(buckets) == len(rows)` in the same cell that prints
the headline. Print the run-level counter next to the grouped rollup; if they disagree, stop.

## Runs are not one stream

`.../actions/workflows/<wf>/runs` without `branch=` spans every ref that runs that workflow. With
`group: ${{ github.workflow }}-${{ github.ref }}` each ref is a separate group, so concurrent rows are
**branches, not a queue**.

Measured: four rows that read as a saturated suite were one `main` push plus three pull_request refs
(`ci/...` ×2, `fix/...`), oldest 10.3 min, every queue latency 0.0 — the group was doing its job and the
runs never contended. Filtering to `branch=main` left four runs in two hours. The same blind spot also
mis-attributed a green: a run cited as "the post-fix run on main" was `pull_request` on a feature branch.

Print `id / head_sha / event / head_branch / status / conclusion` on every row. Queue latency is
`run_started_at − created_at` per run — not duration, and not the delta between consecutive runs.

## Path filters move the denominator

`commits_per_hour × run_duration_hours` counts every commit, but a workflow with `paths:` only has to
cover the ones that match. Measured: ~34 commits landed per suite run while the suite itself fired four
times in two hours, i.e. most commits were never in scope. Either compute the ratio over commits touching
the filtered paths, or report the raw number as repository churn — never as proof that the gate is stale.

## Comparing million-line artifacts

`difflib.SequenceMatcher` on ~1.5 M lines does not finish inside a tool timeout. For "is this churn real
content or reformatting?" the answer is a **multiset** comparison:

```python
from collections import Counter
a, b = open(x).read().splitlines(), open(y).read().splitlines()
inter = sum((Counter(a) & Counter(b)).values())
print(len(a), len(b), inter, 100*inter/len(a))
```

Order-free, O(n), one second. Then read the residual lines: if they are value changes (a status count,
a timestamp), the churn is content; if only ordering moved, it is serialisation.

## Parsing workflow YAML

**Comments read as declarations.** A regex like `cancel-in-progress\s*:\s*(.+)` matches the prose inside a `#` comment, and repos that document their history in comment blocks put the *old* values there. Measured: a census returned 421 matches where only 403 were real values, and 3 of 50 files flagged as `cancel-in-progress: true` actually declared `false` — one of them carried fifteen lines of comment quoting the setting it had already changed, so the file named in the report contradicted its own body. Any regex census over YAML must skip lines whose first non-space character is `#` and strip trailing comments outside `${{ }}`:

```python
for line in text.splitlines():
    if line.lstrip().startswith("#"):
        continue
    code = re.sub(r"\s+#(?![^{]*\}\}).*$", "", line)
```

Publish the two counts (`naive` vs `comment_aware`) when they differ — the gap is the proof the fix was needed.

**`compare` truncates `files` at 300.** `repos/.../compare/<base>...<head>` returns at most 300 entries in `files`, so "300 files changed" on every PR is the cap, not the change set. Intersecting that list with a branch's own file list under-counts overlap silently. Use a local clone (`git diff --name-only`) or invert the question per file (compare blob shas at the two refs) when the exact set matters.

Hand-rolled scanning of the `on:` block breaks on quoted keys (`"on":`) and on triggers declared as a
list, and a regex like `((?:\n\s+.*|\n)*?)` backtracks catastrophically on a 300-line file (tool
timeout, no output). Use a real parser:

```python
import yaml
d = yaml.safe_load(open(p))
onk = d.get("on", d.get(True, {}))       # PyYAML maps bare `on:` to the boolean True
keys = set(map(str, onk)) if isinstance(onk, dict) else ({onk} if isinstance(onk, str) else set(onk))
```

## Estimating scheduled load from cron

A cron field `a-b/N` fires `(b-a+1)/N` times, not `b-a+1`. Expanding `5-59/30` as a plain range
overstates one workflow by 27×; a first pass that ignored `/step` produced 379 starts/hour against a
correct 145 and would have inverted the conclusion. Expand `*/N` and `a-b/N` explicitly, then sum.

Useful reality check: mean starts per minute-of-hour versus the peak. Measured spread was flat (mean
5.8, peak 16, three minutes above 2× mean) — i.e. no thundering herd, so cron was not the driver of
queue latency and the fix had to be elsewhere (the push stream).

## Reading state on disk

- **mtime is not a change signal in a fresh checkout.** A sparse/full clone stamps every file with the
  checkout time, so "modified in the last N hours" matches thousands of untouched files. Use
  `git -C <wt> status --porcelain` and read the diff.
- **Prune with care in directory walks.** Excluding `cache` and capping depth at 4 excluded exactly the
  two roots where the workspaces lived; a search that finds nothing is not evidence of absence until
  you have listed the roots you scanned.
- **Find the worktree's real location before concluding it is gone.** Empty directory = cleaned; a
  `.git` *file* (not directory) means it is a linked worktree, and `git worktree list` from the parent
  repo names it.

## Judging "is this line inside the same block?"

A backward line-window heuristic ("is there a `status =` within 60 lines above this `continue`?") crosses
block boundaries and mislabels the exit as classified. Either walk the enclosing block by indentation,
or parse the module (`ast`) and compare node ranges. A window is not a scope.

## Attributing a fix's blast radius: intersect, don't adopt

A remediation tool often reports one list ("rows whose rung changed") mixing several causes. Intersect the
reported list with the rows whose **inputs** actually moved before writing a sentence that attributes them
to the fix:

```python
changed = {r["id"] for r in rows if r["input_before"] != r["input_after"]}
caused  = changed & set(report["flagged_ids"])
```

Measured: a report named 86 rows as moving because of a clustering defect; only **13** had a changed cluster
count. The other 73 had byte-identical statistics and were moving for a different reason entirely. The tell
was in the sample rows — `t 2.02 → 2.02`, `clusters 244 → 244` — no input had changed, so the stated cause
could not be producing the effect.

Corollary: when a fix does land, **re-run the structural counter**. Ordering fixes move code around and can
add an instance of the very defect they close; a count that went 2 → 3 after a "fix" is the fix's own
regression, not the old one surviving.

## Counterfactual fields are not findings

A report column named `ladder_rung_changes_t_only` reads like "these rungs changed". Read the function that
writes it before reporting the consequence: a tool can deliberately **not** apply its own recomputation and
publish an upper bound instead ("a lower bound on the demotions and an upper bound on the promotions", with
PBO/DSR/OOS excluded by design). Two rules follow:

- **Quote the direction of the bias** whenever you cite such a number: an upper bound on promotions is not
a count of promotions.
- **An artifact that stores a counterfactual beside `applied: true` must label which fields were applied.**
If it does not, that labelling is the defect to file — not the drift you inferred from the field name.

## Decompose an aggregate delta before repeating it

"The regen lost 457 trades" is one number and usually several causes. Split it row by row and group by
mechanism before reporting; the causes do not share a fix.

Measured: −457 was 455 trades from one rule registry being silently dropped plus **2** from a truncated
price panel — and the 2 also carried four more rows whose trades were **re-dated** rather than removed, so
the honest scope was 6 rows touched, not 2 trades lost. A per-row diff of `len(trades)` and `max(exit_ts)`
between two artifact versions surfaces all three shapes at once: dropped, re-dated, and untouched.

## An artifact's timestamp is the end of its run, not the age of its data

`generated_at` — and the commit time of the artifact — is written when the job **finishes**; the inputs were
read when it **started**. Measured: two consecutive regens of the same artifact ran 36.9 and 47.5 minutes, so
the pair"00:02 vs 01:23" was really inputs fetched at **23:25 and 00:36**. The analysis held; the timestamps
quoted did not, and a reader could not tell which clock was meant.

- Compare artifact versions by **fetch** time (`run_started_at` of the producing run), and say which clock you
  are using.
- A job whose duration approaches its schedule interval ships an artifact already stale by its own runtime, and
  consecutive runs can overlap — one fetching inputs while the other is still writing the artifact.
- Ask for the one field that fixes both this and the freshness invariant below: stamp **per-input `max_date` and
  `fetched_at`** into the artifact. It makes the artifact self-dating and gives the invariant something to
  assert on.

## Freshness must be monotonic per unit

A rebuild from upstream feeds can carry **less** data than the run before it. Assert that each row's or symbol's
`max(date)` never decreases between runs; that single invariant caught six regressions among the fifteen rows a
run-level total had shown as a 2-trade loss. Freshness is also not one value per run: within a single regen the
equity/ETF panels ended five sessions earlier than the futures panels while FX had advanced a day, so publish a
**per-symbol max-date table** rather than a run-level "data as of" line. A backwards `max(date)` is a data
incident, not a refresh — and rows that keep their count while their last date moves back are a silent history
rewrite, which reads as "nothing changed" in any `len()`-based diff.

## Is the mean real, or five trades?

Before quoting any average return or edge, run the concentration probe. It is three lines and it changes
conclusions:

```python
nets = sorted(net_pcts)
total, top5 = sum(nets), sum(nets[-5:])
print(len(nets), total, top5, total - top5, statistics.median(nets))
```

Two diagnostics fall out: **`top5 / total`** (how much of the result sits in the five best observations) and
the **sign flip** (`total > 0` while `total − top5 <= 0`). Report the median beside the mean — they diverge
exactly when the tail carries the result.

Measured on one board: the median positive row had **59 %** of its entire P&L in its 5 best trades; **42 of
158** positive rows had 100 % of it there, and 42 of 223 rows flipped sign under the trim. One row with
3,427 trades had a top-5 sum **3.1×** its total — no `n` gate catches that, only a concentration ratio does.

Calibrate the alarm by tier: rows with no n-gate below them, or rows whose status is already suspicious, are
where this fires; the promoted tier may be clean, and saying so is what keeps the finding usable. Then check
what the descriptive fields claim — a rule named `basis_carry` whose every trade is a 7-day short of one
symbol, all exits `CONVERGENCE`, is a directional bet mislabelled, and the label is what a reader sizes on.
