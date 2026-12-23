# Proving or killing a suspected workflow defect before you ship a fix

A workflow audit produces two failure modes that both look like diligence: shipping a fix for a defect that does not
exist, and clearing a defect that does. Run every candidate finding through these checks before it becomes a commit,
a PR body, or a manifest entry.

## 1. Execute the block, don't read it

Extract the `run:` body exactly as written, substitute every `${{ ... }}` with a representative value, then run
`bash -n` on it — and actually execute it where that is safe.

- A YAML block scalar reflows nothing, but every line of a `run: |` is one shell stream: a missing closing quote on
  one line is closed by the opening quote of the next, so the statement parses and the annotation text swallows the
  following `if`. Read that as a defect at your peril — `bash -n` either reproduces it or kills it.
- Test both arms of any variable-gated step (`VAR=1` and unset). "This if can never fire" is only true if both
  runs agree.
- `echo "…" >> "$GITHUB_OUTPUT"` plus `set -o pipefail` above the pipeline is a truthful rc handoff. Do not call a
  `python … | tee` step masking when `pipefail` is set and a later step reads the output — read the run first.

### 1a. Escaping survives three layers — verify by running, never by eye

A `run: |` body is a YAML block scalar, then the shell parses it, then a `python3 -c "…"` inside it adds a fourth
quoting layer. Each trap below produces a broken script that still reads correctly:

| construct | mechanism | write instead |
|---|---|---|
| `d.get("error","unknown")` added inside a `python3 -c "…"` body | the `"` closes the shell string, so the remainder of the line becomes shell | escape it as `d.get(\"error\",\"unknown\")`, matching the surrounding file |
| `+${value:.2f}` | `$` in a double-quoted shell string is parameter expansion → `bad substitution` | drop the `$` (`+{value:.2f}`) or use a word like `USD`; a currency glyph is not worth an escaping bug |
| `w["algorithm"]` | not escaping — a hard subscript on a key the row may omit | `w.get("algorithm","?")`, and `float(... or 0)` for numbers |
| `python3 - <<'PY' >> "$GITHUB_STEP_SUMMARY"` | every `print`, including `::error::…`, lands in the summary file; a markdown blockquote is not an annotation | write the summary explicitly (`open(os.environ["GITHUB_STEP_SUMMARY"],"a")`) and let annotations print to stdout |

All three were caught by executing the block, none by reviewing the diff.

### 1b. Execute against a stubbed dependency across response shapes

Reading a network step tells you only its happy path. Run it against canned bodies:

1. `yaml.safe_load` the workflow, iterate `jobs.<job>.steps`, take each `run:` string verbatim.
2. Build a temp shim dir prepended to `PATH`: a fake `curl` (`#!/bin/sh` then `cat "$CANNED"`) and a `python3` wrapper
   that `exec`s the absolute interpreter. `os.chmod(path, 0o755)` — a `sh` wrapper without the exec bit is invisible.
3. Serve at least five bodies: `ok:true` with rows, `ok:true` with zero rows, `ok:false` with an error, an **empty**
   body, and a non-JSON body (`<html>502 Bad Gateway</html>`).
4. Record `(case → rc, and which ::error/::warning was emitted)` for every step, before and after the change.

The before/after pair is the proof; an after-only column shows merely that something runs. The empty and HTML bodies
are where a masked step collapses — a step returning 0 for a 502 page was never a gate.

## 2. Verify the claim against the file on the remote branch, not against your edit

A replace call that reports success can change zero bytes. After any scripted edit, re-read the committed content and
**count the token**: `continue-on-error` count, `|| echo` count, `sys.exit(1)` count, `"::error::"` count. A count is a
measurement; "the edit applied" is a hope.

Quote the count in the report. `removed 5 continue-on-error, stripped 5 '|| echo' fallbacks, added 3 sys.exit(1)` is
falsifiable; "removed the masks" is not.

### 2a. Verify a file's *existence* against the API, not a local tree

A local clone of a busy repo is stale in both directions and every "this path is missing" finding inherits the lag. One
pass over six suspected dead path filters produced **four false positives** because the working tree predated the files;
the contents API returned a sha for each. This was the third time clone staleness produced a wrong defect claim.

- Test existence with `GET /repos/{o}/{r}/contents/{path}?ref=<default branch>` (404 is the only proof of absence), or with
  `git ls-tree -r --name-only` against a **freshly fetched** `origin/<branch>` — `git fetch origin <branch> --depth=1` is
  seconds and authoritative.
- Never read `origin/main` from the working tree, and never trust a gitignored-artifact claim without checking
  `.gitignore` too.
- Name the ref a negative finding was tested against. "Missing" without a ref is an unverified claim; "404 at
  `refs/heads/main` at <sha>" is a finding.

## 3. Decide whether a swallow is compensated

Three masks in this order of visibility:

| mask | what it does |
|---|---|
| `continue-on-error: true` | job result ignores the step's exit |
| `\|\| echo "…: $RESULT"` / `\|\| true` | the exit code is replaced by a command that succeeds |
| `print(f'Error: …')` with no `sys.exit(1)` | the script reports a failure and returns 0 |
| the script returns 0 on a verdict | `GATE: FAIL (need DSR>=0.85)` printed, then `return` — the exit status never encodes the verdict, so **no YAML change can make it fail** (see 3e) |

Before removing one, find the compensating exit:

- `RESULT=$(curl …) || true` followed by `python3 -c "json.load(sys.stdin)"` **is compensated** — a failed fetch leaves
  an empty body, `json.load` raises, the step exits non-zero. Removing the `|| true` makes it worse: under `set -e` a
  transient network error aborts before the message that names the endpoint.
- `continue-on-error: true` on six steps that a later step gates on `steps.<id>.outcome` is **not** masking — the
  outcome is read pre-mask. Six `continue-on-error` in a row is not evidence; the run's failing step name is.
- `ok: false` printed and then returned 0 is never compensated. That is the class worth removing.

### 3b. Expect the mask to be hiding a live crash

Removing a mask often makes the step fail on **valid** data, because the swallow was also absorbing a latent bug: a
hard subscript like `w["algorithm"]` raises `KeyError` on any row without that key, and under `continue-on-error` plus
`|| echo` that had always read as a pass.

Treat it as a second finding, never a reason to restore the mask. Replace hard subscripts with `.get(default)` and
coerce numbers with `float(x or 0)`, so one malformed row degrades the printed output instead of failing the gate.

### 3c. Gate the contract, not the volume — measure the live payload first

Fetch the endpoint and look at real values before deciding what fails:

- `ok:false`, a transport failure, or an unparseable body is a **contract** breach — fail.
- `ok:true` with zero rows is frequently legitimate (a quiet market). Measure it: if the live payload returns 0 today,
  failing on zero reddens the workflow the moment it lands. Emit `::warning::` and keep rc 0.

A threshold chosen from intuition rather than a measured payload is how a repaired gate becomes a false red.

### 3d. A green run is not proof the remote side advanced

`ok:true` in the payload a step consumes means the step did not crash — not that the work happened. Look for
evidence of work actually done before you clear a "the scan is broken" finding, and before you file one:

- **Implausible speed with all-zero counts is a stub, not a quiet market.** A response like
  `{"ok":true,"coins_processed":6,"winners_found":0,"elapsed_sec":0.018}` that also claims
  `"real_market_data": true` is self-contradicting — no live fetch of six tickers finishes in 18 ms. Compare
  `elapsed_sec` against the number of units processed before accepting any zero-result success.
- **A frozen timestamp field is not automatically a stalled writer.** A stats endpoint whose `last_scan` sat 7 h
  behind with `total_scans` unchanged looked like the same defect as a genuine stub — until the run log showed
  `Pairs scanned: 113 / Elapsed: 8.72s / Resolved: 2`. That field advances only when a row is *inserted*, so a
  quiet market freezes it while the scanner works normally. Read the log for the work, then report the field as
  misleading rather than the writer as dead.
- **Chase a truncated result back to the code that produced it.** One cache path in `sys_get_temp_dir()` shared by
  every caller lets the smaller caller's payload satisfy the larger one for the whole TTL — a BTC-only regime
  fetch served a full market scan and cut it to a handful of rows. The cache key must hash the request (the URL
  set), never be a constant name.
- **A digest or issue entry naming a failure is a candidate, not a verdict.** Re-query the run before acting:
  `conclusion` first, then `--json jobs` for the step that actually failed. Within ~20 minutes of one triage
  digest, three of seven entries had already cleared — a re-run flipped the conclusion to success, a fail-loud
  freshness gate passed on its next cycle, and a pin-floor violation had been fixed by a commit landing after
  the  snapshot. Report which entries cleared and why; a phantom red costs the same review time as a real one,
  and acting on it produces a fix PR that lands nothing.
- **A monitor that reads one file is reporting that file, not the pipeline.** A health monitor published
  `action: halt, ml_trading_enabled: false, features_online: 0` during a green run — its only input was a
  `feature_health_report.json` generated **197 days earlier from 5 picks**. Nothing in the output said so. When a
  verdict is derived from a stored artefact, publish the artefact's `generated_at`, an age in days, and a `stale`
  flag beside the verdict; past a stated max age, fail closed **with the age in the reason** (`… is 197 days old
  (> 7d): health_score=0.06 describes an old picks sample, not the current pipeline`) rather than repeating a
  months-old number as today's measurement.
- **A metric that is always zero is usually reading a key nobody writes.** `features_online` was 0 for every run
  because the reader looked for `features_online` → `active_features` while the writer emits `alive_features`; the
  "0.0% coverage" was a wrong-key artifact, not a measurement. Any field that never moves deserves the same test as
  a green badge: feed the reader a payload with the field populated and assert the output changes. Fix the key, and
  add the assertion to a test so the next rename reddens instead of silently zeroing.
- **A fallback that logs is still a fallback.** `score_signal: ML path failed … falling back to heuristic scorer`
  appeared **16 times in one run** (one error value, 14 symbols, 6 strategies, zero successful scoring lines) under
  a step whose conclusion was `success`. The model was not in the pipeline at all, yet every downstream number looked
  normal. Count fallback lines per run and treat a non-zero count as a defect to report, not a warning to note; a
  paired artefact may confirm it (`ml_trading_enabled: false`, `ml_position_multiplier: 0.0`).

### 3e. The exit status must encode the verdict

Removing the YAML masks is only the outer layer. Open the script: if it computes a verdict and then `return`s, unmasking
changes nothing — the step's rc is 0 whether the gate passed or failed. Grep the verdict path for `sys.exit` before you
promise a gate can now block.

Three states, three treatments:

| state | treatment |
|---|---|
| the gate did not run (exception, unparseable body, transport failure) | `::error` + exit 1 — no verdict exists, so nothing was checked |
| the gate ran and failed | `::warning` naming the verdict — a measured negative result is a research finding, not a CI failure, and a permanently red workflow trains people to ignore it |
| the gate passed | silent |

Offer enforcement as an opt-in flag (`--fail-on-gate` returning a distinct rc such as 3) instead of making the workflow
red forever, and keep the default's meaning stated in the step name.

### 3f. Restore failure semantics without starving the pipeline

When masked steps feed a commit/publish step, un-masking them is worse than the disease: the first failure skips the
commit, so a transient error silently stops the refresh. Keep the masks and add one aggregator step **last in the job**:

- give every masked step an `id:`
- pass each pre-mask outcome in via `env: O_X: ${{ steps.x.outcome }}`
- exit 1 listing every step whose outcome is not `success` — a crash now reds the run, *after* the commit lands
- read the payload files those steps wrote and surface their verdicts as `::warning`, embedding the payload in
  `$GITHUB_STEP_SUMMARY` so the numbers are visible without a log dig

This is the shape a mask-detection heuristic must treat as compensated: a masked step whose id appears in another step's
`steps.<id>.outcome` reference is not silent, and the rule should *report* that count rather than drop the finding.

## 4. Acknowledged ≠ deleted

When you add a mechanism letting an author declare a mask justified (inline comment, allow-list entry), the report
must **count** the acknowledged items as their own category. A rule where a comment silently removes a finding is the
"gate that cannot fail" problem wearing a different hat.

Same principle for your own claims: when a gate you wrote rejects your own fix (a manifest entry citing a string that
does not exist), do not weaken the gate — make the claim true or correct the claim, and re-run.

Never write "a dispatch produced X" without the run id in hand.

### 4a. A run inherits the sha it was **queued** with, not the one it starts with

Between `created_at` and `run_started_at` a merge can land, so a run that began 40 minutes after a fix merged can still be
executing pre-fix code. Two separate reports attributed a result to the wrong commit this way.

1. Read `head_sha`, then read the file **at that sha**: `contents/{path}?ref={head_sha}` and grep for the fix's marker
   (`def _push_rows`, a renamed key, a backticked reserved word). Present/absent at that ref is the verdict.
2. Before reading the log, **state a falsifiable prediction** from that reading — "because this sha predates the fix, step
   13 must still print `no such column: timestamp`" — then check. A prediction confirmed by the log is evidence; a
   conclusion assembled after reading the log is a story.
3. When the run cannot carry the fix, say so plainly and name the next run that can (by its cron slot), plus the marker it
   must show. "Waiting on run X" is not a validation.

Baselines deserve the same treatment: two samples of a step's duration are not a baseline. One step measured 12.2, 16.9,
10.4 and **1.0** minutes on effectively the same code, which invalidated the savings claim built on the first two. If the workflow cannot be fired (manually disabled,
archived, a trigger you cannot reach), say the fix is verified at step level only and name exactly what is missing — an
inferred observation is the same defect as a green badge over a failed step. When you catch one, correct every place it
was published (PR body, report, commit message), not just the newest.

## 5. Coverage laundering check

Before relaxing a gate to accept a fallback field (`_writer`, `_owner`, `unknown`, `default`), count the distinct values
of that field across the failing population.

- One distinct value on every row means it names the **copier**, not the producer. Accepting it reports a perfect score
  while knowing nothing new.
- The honest fix is to carry the real field through the handoff chain. Find where it is dropped: usually a SELECT that
  reads it, a transform that rebuilds the row field-by-field, and a writer that rebuilds it again — each rebuild is a
  drop point.
- Absent upstream must stay absent (`None`), so the metric keeps counting the genuinely missing rows.

## 6. Negative proof for the regression test

Write the test, run it green, then **strip the fix back out** in the working tree and confirm the test fails. A test
that passes both ways asserts nothing. State both directions in the report (`3 passed` / `3 failed with KeyError`).

Fixture note: when the writer resolves its target from a module-level `ROOT`, monkeypatch that constant at a temp dir
instead of widening the production signature just to make it testable.

## 6a. Read the artifact's own header before diagnosing it

Workflow files, report generators and gates in this fleet carry dated `CORRECTION` / `NOTE` / incident comments above the
the thing you are about to call broken. Two diagnoses were reversed by reading them, and the third near-miss would have
shipped a regression:

- A gate that "cannot fire" had said so in its own header, with the reason (its path is gitignored). The fix that had
  already landed was defensive, not a restoration — name which one you shipped.
- A trigger scoped to `branches: ['**']`, widened from a prefix allow-list, had a comment explaining that a conflicted merge
  left twenty workflow files dying at parse time on a side branch. Scoping it back to the default branch would have removed
  ~200 runs/day **and** re-blinded the gate to the exact defect class the report was about.

**A measured duplication is not automatically waste.** Before deleting the second invocation, read why the first is scoped
as it is: the cost you are removing may be the coverage someone added yesterday. Write down the trade (what is lost for
fork PRs, for branches that never open a PR) and leave the decision to the owner rather than shipping "cleanup".

## 6b. A stale snapshot is a wrong answer with good formatting

When a corpus stores its own copy of a YAML that something else maintains, the copy drifts and any tool reading the wrong
copy certifies stale code:

- Two copies existed per workflow (a maintained `latest/` and an unmaintained root copy); 305 of 443 disagreed while the
  freshness gate reported zero stale, because it only knew about one of them. Any census, purpose summary or frequency
  number computed from the unmaintained copy describes code that no longer exists.
- A ratchet with a hand-bumped ceiling is the symptom, not the fix: it climbs every time you refresh the maintained
  copy. **Fix the writer, then lower the ceiling.** Make the refresh path write every copy it finds (measured:
  divergence 305 → 12 and stale copies 32 → 0 in one run, letting the ceiling come down 299 → 12; the remainder were
  slugs with no upstream file to sync against). A ceiling you must raise each cycle is a report that the copies
  exist, not that someone wrote one.
- **Before deleting a "legacy" duplicate, grep every reader.** Three tools read the root copy — one of them using it
  as the snapshot it cited as evidence — so the deletion would have silently changed what those reports described.
  Prefer the maintained copy in each reader first (same fallback pattern: `latest/` if present, else root), then
  delete, then re-run the divergence gate.

## 7. Quote a freshly recomputed number

Any figure copied from a stored artifact or an earlier cycle is stale by construction — the underlying file rolls.
Recompute from the artifact at the moment you quote it and state the population (`453/500 rows`), then compare against
the stored figure rather than assuming they agree. A metric that moved *against* your fix is a finding, not a problem
to smooth over.

## 8. Mechanics on this host

- Run Python checks with the absolute interpreter and a cleared `PYTHONPATH`/`PYTHONHOME`; a bare `python` inherits
  whatever the shell carries.
- `pytest` collection can die on an auto-loaded third-party plugin before a single test runs. Set
  `PYTEST_DISABLE_PLUGIN_AUTOLOAD=1` and pass `-p no:cacheprovider`; then the failure output is your test's, not the
  plugin's.
- Edit workflow YAML line-based and derive indentation from the neighbouring line. A hand-written comment block one level
  too deep inside `on:` parses as a broken mapping, and an unquoted `- name: Gate: step outcomes` splits on the second
  colon (`mapping values are not allowed here`). Re-run `yaml.safe_load` after every edit — it costs milliseconds and
  catches both.
