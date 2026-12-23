# Writer contention, silent green no-ops, and push-helper misuse

Three failure shapes that look like "flaky CI" and are not. Each one is cheap to prove and each has a fix
that is not "retry" or "raise the timeout".

## 1. Push budget exhausted = writer contention against a storm-commit branch

The log tail names the budget, never the cause:

```text
error: failed to push some refs to 'https://github.com/<o>/<r>.git'
##[error]Commit/push budget 300s exhausted before backoff; aborting
```

Measure the write rate before touching the workflow:

```bash
# 100 commits is the API page size; on a storm-commit repo it covers minutes, not days
gh api "repos/{o}/{r}/commits?sha=main&per_page=100" \
  --jq '[.[]|.commit.committer.date]'          # then compute the median gap
grep -l safe_commit_push .github/workflows/*.yml | wc -l          # writers
grep -l SAFE_COMMIT_INDEX_ONLY .github/workflows/*.yml | wc -l    # writers using the overlay mode
```

Report "median commit gap N s, X writers, Y using index-only, and of the red workflows these failed on push
budget". A measured example: median gap 17 s, 35 writers, 2 in overlay mode, 5 of 12 red workflows on push
budget — that is a root cause; "the push is flaky" is not.

- **Raising `MAX_TOTAL_SECONDS` is not the fix.** It turns a fast red run into a slow red run; the contention
  is unchanged. A global serialize group is also wrong — it queues every writer, and the shared helper's own
  header forbids it.
- **The two levers that work:** the index-only overlay mode (push only your own paths onto origin's tree
  instead of rebasing the whole tree) and cutting the commit cadence of the cosmetic writers (those that push
  a timestamp-only data refresh every few minutes are usually most of the rate).
- **A big budget plus overlay mode is still not proof the writer is fine.** One workflow with a 1500 s budget
  and overlay enabled also exhausted it. Quote the budget value next to the measured gap.
- **The budget bounds network retries, not local work — do not derive a ceiling from it.** `MAX_TOTAL_SECONDS`
  is checked *between* attempts, and each attempt can still spend a fetch, a pull and a push at their per-op
  caps (`GIT_NET_TIMEOUT` default 120 s, `GIT_PULL_TIMEOUT` default 75 s). **The ceiling is
  `SAFE_COMMIT_MAX_RETRIES` × (fetch + pull + push caps), not `budget + one attempt`**: the budget check only has
  to pass once, after which every one of the 8 default retries may spend its own 315 s, so the real envelope is
  ~42 min on a 480 s budget. Quoting "~13 min", then "~16 min", then having to retract both is the signature of
  deriving a bound from the budget variable instead of from the retry count times the per-op caps.
- **Tell lost push races from local work by the retry counter, not by arithmetic.** The helper prints
  `=== Push attempt N/8 (budget 480s) ===`; a climbing N over an unchanging tree is contention against the moving
  tip, while a step that spends 20+ min with no new attempt line is in local indexing/commit (a 50–100 MB JSON
  plus an alternate index), which no helper knob bounds. Read the step's own `started_at` from
  `/actions/runs/{id}/jobs` either way, and report the counter rather than a verdict about which side it is.

## 2. A green run that can never read its input

A job that loads an input file exits 0 forever when that file can never exist on a fresh checkout — the log
prints a warning-shaped line, the step "succeeds", and nothing is done. Test the input's existence-in-git, not
the run's colour:

```bash
git ls-files --error-unmatch <path>   # rc 1 = not in the repo at all
git check-ignore -v <path>           # names the .gitignore rule hiding it
```

- Ignore-matched and untracked ⇒ the workflow must fetch or generate the input before use, **and fail loudly**
  (`::error::` + non-zero exit) when it is missing. A `return []` on a missing file is a guaranteed silent
  no-op on every schedule.
- **Keep the genuinely-empty case green.** "Input absent or unparseable" fails; "input present, zero rows
  qualify" passes and logs the counts. Collapsing these two into "no work" is what hid the defect.
- Prove the fix from both directions: run the fetch/validate step verbatim (extract the `run:` block from the
  parsed YAML and execute it) and show a row count, then repoint it at a 404 and at a document missing the
  expected key, and show the step exits non-zero with the annotation.
- A trader/publisher that still produces zero output after the input is fixed is a second, separate defect:
  print the filter counts ("18 active, 2 crypto, 0 pass thresholds") so an unreachable threshold is visible in
  the log instead of hiding behind the missing-file message.

## 3. The shared push helper commits AND pushes — calling it bare exits 2

A repo helper named like `safe_commit_push.sh` typically takes `"<message>" <file> [file...]`, does the commit
itself, and rejects a bare call:

```text
ERROR: No commit message given. Usage: safe_commit_push.sh "message" <file> [file...]
       This helper commits and pushes; it is not a push-only tool.
```

An instant step failure (duration `0s` on the job page) after a successful `git commit` in the same `run:` block
is this, not a push error. Two rules:

- Do not pair a hand-rolled `git commit` with a bare helper call. Either let the helper commit and push
  (message + paths as arguments), or run `git commit` and push directly — never half of each.
- Prove the corrected invocation without pushing to GitHub: clone into a throwaway dir, `git init --bare` a
  local remote, seed `HEAD:refs/heads/main`, then run the exact step body against the bare remote and read the
  final `Pushed successfully` plus `git log` of the bare repo.

## 4. Green run: work regenerated, artifact never published

A run can rewrite the artifact, fail its own certification gate, refuse to publish, and still conclude
`success` — so the board freezes while every badge stays green. The tell is a step output the commit path
reads and the run-level verdict does not:

```text
hub_canonical=false
Stale hub blocked from this commit (anchor/evidence gate did not pass)
Your branch is up to date with 'origin/main'.
```

- **Separate "did the work" from "published the work".** A flag like `regen_ok` / `written` means the file was
  produced; the flag the commit step branches on (`canonical`, `certified`, `allowed_to_publish`) is what
  decides publication. A verdict that tests only the first converts a refusal into a pass.
- **Audit by diffing two lists**: every `steps.<id>.outputs.*` the verdict step tests, against every output the
  commit/publish step branches on. Anything on the second list and not the first is a silent-freeze path.
- **Prove it from logs, not badges.** Count *successful* runs in the window whose log carries the refusal string
  while the artifact's last commit stays put. Three green runs over 19 h with an unmoved blob is the finding;
  "the board looks stale" is not.
- Fail the run on that flag once found, with `::error title=<artifact> not published::` naming the gate, so the
  next occurrence is red instead of silent.

## 5. A timeout set below the file's own measured maximum

Workflow files often document their own runtime distribution — read the comment above `timeout-minutes`
before trusting the number:

```yaml
# measured runtime is 63-125 min (timeout-minutes: 115)   <- cap sits under the observed max
timeout-minutes: 115
```

A cap below the observed maximum guarantees periodic cancellation, and it fires wherever the job happens to
be — usually inside deploy/publish, so a partial publish is the outcome the earlier bump was meant to prevent.
Set the cap above the longest **successful** job with margin, and confirm it still terminates the longest
**hang**. On a public repo minutes are not billed, so the cost of a larger cap is wall time on one job, not money.

- **Measure job time from the job, not the run.** `updated_at − run_started_at` includes concurrency-queue wait,
  and `timeout-minutes` does not count queue time. A run queued behind a `cancel-in-progress: false` group can
  show 239 min wall-clock under a 115 min cap and never have been killed. Use `/actions/runs/{id}/jobs` →
  `started_at`/`completed_at`; a job whose `started_at` is older than the cap is clean evidence, an aggregate of
  run durations is not.
- **Rank by outcome, not by length.** The longest runs on a busy repo are usually failures (hung, or
  queue-inflated). Justify the new cap with the longest *successful* duration and quote the longest failure as
  the bound on how long a hang may run.

## 6. Cutting run frequency without breaking the merge path

- **Census one workflow at a time, one cheap call each:**
  `/repos/{o}/{r}/actions/workflows/{id}/runs?created=%3E%3D<iso>&per_page=1` returns `total_count` for the
  window. 385 active workflows cost 385 small calls; paging repo-wide `/actions/runs` to the same window costs
  hundreds of pages and hits the cap, so don't.
- **A guard whose job only reads one file type belongs on a path filter of that type — on both triggers.**
  Asymmetry is the tell: `push` carrying `paths: ['**/*.py']` while `pull_request` carries none means the PR side
  is running a grep whose answer cannot change. The job's own `--include="*.py"` is the proof, quote it.
- **Except when the guard's founding case is a *stale-tree deletion* — then `pull_request` must stay
  unfiltered.** A merge can delete protected files through the **merge diff** while the PR itself touches
  none of the protected roots (stale branch, merge-base drift), which is exactly the violation such a guard
  exists to catch; a `paths` filter on the PR trigger skips that run. Decide by asking what the violating
  diff looks like, not by the job's file-type scope. Measured split on one such guard: **451 pull_request vs
  549 push in a week** — PRs were 45 %, so the in-file claim "merges are rare relative to pushes" was false
  while the behaviour it justified was right.
- **When a comment's reason is false but its conclusion holds, correct the comment and leave the code alone.**
  A wrong reason left in place invites the next pass to "fix" a correct filter using a measurement that
  refutes the comment. Replace it with the measurement plus the real justification, and end with an explicit
  do-not-change instruction.
- **Before filtering a `pull_request` trigger, prove a skipped check cannot block a merge.** Branch protection
  may be off (`branches/main/protection` → HTTP 404) while a ruleset still governs: list `repos/{o}/{r}/rulesets`,
  then `/rulesets/{id}`, and check `rules[].type`. Only `deletion` + `non_fast_forward` (no
  `required_status_checks`) makes a path-skipped run safe.
- **Verify a workflow edit by readback, not by the PUT's 200.** Re-fetch at `main`, `yaml.safe_load` it, compare
  byte-for-byte with what you staged, assert the EOL state did not change, and print the parsed step count so a
  truncated write is visible.
- **A string-level edit can silently apply nothing, and every downstream check still passes.** `str.replace(old, new)` returns the
  input unchanged when the anchor does not match byte-for-byte — and inside a workflow the anchor usually *does* carry the
  heredoc's indentation (10 spaces for a `run: |` body), which an unindented anchor never matches. The YAML still parses, the job
  count is unchanged, and a `changed = s != before` flag computed in a different statement can be satisfied by an unrelated edit
  in the same cell. Measured: a helper definition plus two counter constants never landed while the call site that referenced them
  did, so the file was one edit away from a `NameError` and read as fully patched.
  **Assert the specific new text exists** (`s.count('SKIP_IMMUTABLE')` — 4 where 1 was found), not that the file changed, and
  re-grep the identifier you inserted *and* the ones it depends on. Editing embedded Python by replacement has no type checker
  to catch a no-op.
- **Two `--write` passes may both be needed, because a check can race a peer commit.** A refresh (`refresh_workflow_yaml --write`)
  followed immediately by its own `--check` can still report one stale entry when someone lands on that same path between the
  clone and the compare. Re-run the pair once before concluding the tool is broken; two consecutive failing passes on the same
  path is a real finding, one is a race.
- **PyYAML honours YAML 1.1, so `on:` parses as boolean `True`.** `yaml.safe_load(text)["on"]` raises `KeyError`;
  use `[True]`. That is the check being wrong, not the workflow. The key is `True` only when the file writes
  bare `on:`; a quoted `'on':` stays the string `'on'`, and both spellings occur across one repo's workflows —
  read `d.get(True) or d.get("on")` instead of guessing, or you will get `KeyError: 'on'` and `KeyError: True`
  in the same session.
- **Verify your own recorded debt before paying it.** An edit you believe you landed may exist only in a
  working tree: search the target file for the symbol (`0` occurrences) and read that path's commit list
  before writing a revert. Measured: a tuple recorded as an "outstanding revert" for weeks was never on the
  branch at all — `0` occurrences and no adding commit — so the revert would have been a no-op against a file
  that peers had since corrected. An owed revert for an unpushed edit is a phantom; check first, then say so.

## 7. A cancelled run is not evidence of a partial publish

A job killed at its cap may have finished its side effects long before the kill. Before writing "cancelled
mid-deploy, surface left stale", probe every publish target the workflow writes:

```bash
curl -sI <target-url>   # Content-Length + Last-Modified, compared across ALL targets
```

Identical bytes on every target, stamped seconds after the deploy step's `started_at`, means the publish
completed and the cancellation killed only the steps behind it. Measured: three surfaces at 29,226,956 B each,
06:13:24 / :28 / :30 — the deploy step had produced its files 9 s in and was still `in_progress` 74 min later.

- **The harm of a late cancellation is the skipped verification, not a skipped publish.** Everything after the
deploy — freshness check, URL check, a gate whose own name says *blocking*, the deploy ledger — never runs, so a
cancelled run and a verified run are indistinguishable to whoever reads the result next. If you find yourself
hand-checking the surfaces, you are standing in for a step that exists and did not execute.
- **Bound the publishing step as well as the job, so the verdict always gets a turn.** With ~50 min of pre-step
work inside a 120-min job cap, a commit/deploy step that eats the remainder ends the run before the run-level
verdict executes — and a job-cap cancellation writes **no verdict at all**, so a run that passed every gate
disappears with no diagnosis. Size a step-level `timeout-minutes` as `job cap − pre-step durations − verdict
budget`.
- **A cancelled job's log archive can be valid but empty** (22 bytes, `PK\x05\x06`): `/actions/runs/{id}/logs`
returns 200 with no step text. Report the timestamps you do have (`/jobs` job and step `started_at`) and say the
cause is unconfirmed; never name a log line you could not read.
- **`timeout-minutes` enforcement is not exact.** A job declaring 115 min was cancelled at exactly 120.0 min of
job time. Size the margin assuming the platform may overshoot the declared cap.

## 8. Attribute a slow write to bytes before blaming contention

"The commit step is slow" has two unrelated causes with the same look: the tip moves faster than one push
completes, or the tree being pushed is enormous. Measure the second before arguing the first, because only the
first is fixed by touching concurrency.

```bash
# attribute the artifact by field, not by total size
python - <<'PY'
import json, collections
d = json.load(open(path))
for k, v in d.items():
    print(k, len(json.dumps(v)))
rows = d["rows"]
per = collections.Counter()
for r in rows:
    for k, v in r.items():
        per[k] += len(json.dumps(v))
print(per.most_common(8))
PY
```

- **Quote the file's own breakdown.** Measured on a 49.7 MB published artifact: one nested array
  (`evidence.trades`, 106,785 records) was 28.4 MB = 60 %, pretty-print whitespace was 15.5 MB = 31 %, and
  everything a reader would call "the data" was 0.6 MB. "The file is big" is not actionable; "60 % of it is
  one field" is.
- **Check for duplicate publication before buying storage.** The same records are often written to the artifact
  *and* to sidecars (per-row trade arrays, plus `all_trades.json` at 46 MB, plus a 24 MB CSV). List every copy
  with its size and say which one is load-bearing.
- **`indent=` is a size decision, not a style decision.** `len(json.dumps(x))` vs `len(json.dumps(x, indent=2))`
  on the same structure — pretty-printing added 50 % of the compact size here. Switching to
  `separators=(",", ":")` is whitespace-only, so it is the safe half of the fix; removing a field is the
  unsafe half, because N call sites read it.
- **Prove the readers parse before changing serialization.** `grep` each consumer for `json.load` vs
  `read_text`/regex; if any consumer does text matching on the artifact, compact output changes its answer.
- **A payload fix is not validated by the run that is already in flight.** A run holds its own checkout at the
  old commit; the next run is the first that can benefit. Say so instead of implying the fix applied.

## 9. `--autostash` makes the retry commit the whole working tree

A shared push helper that takes `"<msg>" <file>...` can still commit far more than those files. In one helper
the retry path is:

```bash
git pull --rebase --autostash origin "$TARGET_BRANCH"      # pops the stash back into the INDEX
git diff --cached --quiet || git commit -m "$commit_msg"   # commits everything staged
```

`--autostash` restores local modifications **staged**, so the commit after it carries every file the job
rewrote — 46 MB sidecars, CSVs, benchmark panels — and the declared file list is bypassed.

- **The signature is intermittency under one message.** List the commits touching one oversized path and count
  how many carry the writer's message: 3 of the last 8 in the measured case. A race-dependent staging path looks
  like that; a constant one or a second producer would be 8 of 8.
- **Rule out the alternatives in this order before naming a cause:** commit `stats` (files, total changed
  lines), then the parent's timestamp (a parent one minute older proves it is not a stale-base diff), then the
  workflow's `files=(...)` **at that commit**, then every `git add` in the helper (if each targets `"$f"`, the
  list cannot explain it), then code search for the message string (one emitter or several).
- **Do not infer "another producer" from an absence.** No git call in the scripts you read and no match in the
  declared list is not evidence of a second writer — it is evidence you have not read the retry path yet. That
  retraction cost a cycle; state the open question instead of filling it.
- **The fix is a mixed reset before re-staging:** `git reset -q` immediately before the loop that adds
  `files_to_add`, so only the declared paths survive. Verify with `bash -n`, a readback byte-compare, and
  `grep -c 'git add -A'` = 0.
- **It is a feedback loop, and that is why the artifact never moves:** contention → rejected push → autostash →
  whole-tree commit (larger) → next push even less likely to win → more retries. A workflow can pass every gate
  and never publish for hours because of this, with all badges green.
- **Shared helpers need the blast radius stated.** The script is used by every auto-committing workflow, so
  declare the behaviour change: a workflow that relied on the side effect now logs "already up to date" where it
  used to commit, and that string is what to grep in the following runs.

## 10. A guarded import that switches the check off

A verification step wrapped in `try/except ImportError` with a `None` default is disabled by any missing
dependency, silently, forever, with a green badge:

```python
try:
    from alpha_engine.outcome_resolver import compute_pnl as _compute_pnl
except ImportError:
    try:
        from outcome_resolver import compute_pnl as _compute_pnl  # type: ignore
    except ImportError:
        _compute_pnl = None  # verification disabled if module not importable
```

Measured: the workflow installed only `pymysql`, `pandas` was absent, both imports failed, and every hourly run
concluded `success` while each `pnl_pct` recomputation — the guard against two tables drifting apart — was
skipped. Nothing logged the downgrade, so the check's absence was indistinguishable from its passing.

- **A caught exception means the run CANNOT crash there — so a green streak falsifies a crash claim.** Before
  writing "every run dies inside that import", read the run conclusions: four consecutive `success` runs at
  04:58 / 05:58 / 07:01 / 07:58 are proof the code path was guarded, and the `module_not_found` counts you are
  quoting come from an older invocation style (the workflow's own comment may record switching from running the
  script by path to `python -m`). The correct finding is "a check was silently off", which is worse than a crash
  and needed a different fix.
- **Four shapes read as green and all need the same treatment:** install steps ending in `|| true`; a call chain
  wrapped in `except Exception` that sets a `CHAIN_FAILED` flag nobody tests; a verdict that never reads the flag
  the publish step branches on; a caught `ImportError` substituting `None`/`[]`/a no-op function.
- **The remedy is a positive assertion that the guard did NOT fire**, not a louder log line — because the guard
  itself is what would have logged:

```yaml
      - name: Assert <check> is active (a guarded import must not silently disable it)
        run: |
          python - <<'PY'
          import sys
          sys.path.insert(0, ".")
          from alpha_engine import <module> as _m
          if _m._compute_pnl is None:
              raise SystemExit("::error::_compute_pnl is None - <check> is disabled; install what it needs")
          print("<check> active")
          PY
```

- **"Verification is no longer disabled" is invisible in a run conclusion.** Say the validating run must show
  the new step's own line, and do not cite `conclusion: success` as evidence that a silently-off check is back
  on — that is the same badge the defect hid behind.
