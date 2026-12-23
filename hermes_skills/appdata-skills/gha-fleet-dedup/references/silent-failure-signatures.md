# Silent-failure signatures: what a green badge hides

A scheduled workflow is green when its script exited 0 — not when it produced anything. Across a 40-workflow sweep
every silent failure found belonged to one of the families below, and every one of them is visible in the log text.
Scan for these BEFORE reading the conclusion as a verdict.

## 1. Empty config becomes a relative URL

```
SM_API_BASE:                                          <- the variable is empty in the run env
ERROR: POST ingest_regime failed: Invalid URL '/regime.php?action=ingest_regime&key=': No scheme supplied.
Updated Kelly for 0 algorithm/asset combos
```

`No scheme supplied` / `Invalid URL '/...'` means the base URL is empty, not that the upstream is down. Every call is
wrapped, so nothing raises. Verdict: SILENT_FAILURE (data/config), not an outage. Fix: preflight that fails on an empty
required variable before the first request; assert a non-zero product count.

## 2. Frozen counters across consecutive runs

Three green runs printing the SAME numbers is not "stable" — it is a write that never happens:

```
Total Scans: 129          (runs at 20:41, 20:49, 20:58)
Last Scan: 2026-12-09 08:21:18
```

A scan at 20:58 reporting a last scan of 08:21 did not record itself. Confirm by calling the endpoint directly and
re-reading its stats: if the counter does not move after your own call, the write path is dead. Compare at least two
runs — one run cannot distinguish a quiet period from a broken recorder.

## 3. Zero-work loop that still reports success

```
Tickers processed: 0
Cluster alerts: 0
Multi-fund overlap stocks: 0
```

`processed: 0` means the loop iterated over nothing (empty universe, failed fetch, skipped batch) — it is not "a quiet
day". Read the count as a ratio (`0 of 500` vs `0 of 0`) or the failure is unprovable.

## 4. Dry run / feature disabled by missing secret

```
[discord_status] DISCORD_WEBHOOK_URL not set — dry run complete.
Reddit credentials not set — skipping WSB sentiment
FTP credentials not set, skipping 50webs deploy

echo "::warning title=pod-emission::no DB secret — audit skipped"; exit 0
```

The first three announce the degradation and are honest-but-inert: the product has a missing half. The last one is the
dangerous shape — a missing secret takes the `exit 0` path, so the audit never runs and the badge is identical to a
clean audit. Verdict: GREEN with a named missing capability, except the `exit 0`-on-missing-secret shape, which is a
latent SILENT_FAILURE worth fixing (exit non-zero, or write an explicit `skipped_no_secret` marker into the artifact).

## 5. `|| exit 0` / `|| true` on the commit or push

```
git commit -m "Forward test results: ..." || exit 0
RESULT=$(curl ... ) || true
```

These defeat the one assertion that matters: that the artifact reached the surface other jobs read. Detect by grepping
the workflow for `|| exit 0`, `|| true` and `|| echo` tails, then check the run for a commit hash. A run with a
`[main <sha>]` line is fine even if the guard exists; a green run with no commit and a guard is a masked failure.

## 6. Push lost after retries, data "on disk + FTP'd"

```
CONFLICT (add/add): Merge conflict in alpha_engine/data/integration_report.json
error: could not apply <sha>... chore(...): update portfolio state [skip ci]
##[warning]push lost race after 5 retries; data is on disk + FTP'd
```

Verdict PARTIAL_PUBLISH: the artifact reached one surface, not the git surface consumers read. Root cause is usually a
generated file rewritten by several workflows — add/add conflicts are structural, not bad luck. Recommendation: one
writer per generated path, and make a lost push an `::error` when git is the consumer surface.

## 7. Crash hidden behind a per-item `try`

```
WARN strategy <name> failed: <e>        <- one strategy dies, the scan continues
```

Legitimate isolation, but it hides a broken strategy indefinitely. Record the count; if the same strategy warns in
consecutive runs, it is a defect, not isolation.

## 8. A guard that says DISABLED and then publishes anyway

```
[ML REVIVER] DISABLED — fabricated WRs + halted ML layer (ML_AUDIT_...). No picks emitted.
No picks generated.
Merged 8 reviver picks into active_picks.json (total: 91)
```

The generator is disabled and says so, yet a later merge step still pushes picks into the live file — the log
contradicts itself in three consecutive lines and the badge stays green. Read a DISABLED/HOLD line as "this stage
produced nothing", then check every later stage for an artifact count; a merge reporting `Merged N picks` after
`No picks generated` is publishing stale or fabricated rows. Verdict: SILENT_FAILURE at the merge boundary even
though the upstream guard works correctly.

## 9. A pipeline endpoint returns `ok: true` while every stage failed

```
{"ok":true,"elapsed":"0.06s",
 "steps":["Schema: FAILED","Resolve: FAILED","Learning: FAILED","Scanner: FAILED","Dashboard: FAILED"]}
```

Five of five stages failed, the top-level flag says `ok`, and the job is green. The parser only branches on `ok` and
iterates `steps` solely when it is a list of OBJECTS — a list of STRINGS is dropped, so no stage status is ever read.
Two tells make this provable without reading code: a sub-second `elapsed` for a five-stage pipeline, and a `steps`
array whose entries carry their own `FAILED` verdicts. **Read every per-stage list the response contains and fail on
`*: FAILED` regardless of the top-level flag** — a batch API's summary flag routinely reports "request accepted", not
"work succeeded". This is the same shape as #8 (a guard reporting success while its product is absent) but at the
response level rather than between job steps.

## 10. Response-only workflow: the banner prints, the counts never do

A workflow whose entire product is one HTTP response prints its banner (`=== Scanning for momentum winners ===`), calls
the endpoint with the `|| true` tail, and then stops: the expected `Pairs scanned: N` / `Candidates after filter: N` /
`Winners found: N` lines appear in the log only as **indented source code**, never as executed output. When a workflow's
only product is a response body, the verdict needs at least one *executed* count line; a banner, a swallowed exit, and
no numbers is a silent failure, not a quiet market. Detect it by matching the count lines without leading indentation
and confirming they are not inside a heredoc.

## 11. Credentials that authenticate as a user without permission

```
Chunk failed: {'ok': False, 'events_synced': 0, 'events_inserted': 0, 'errors': [],
               'error': "Database connection failed: Access denied for user 'x_events'@'localhost' (using password: YES)"}
Duplicate finder result: {'ok': False, ..., 'error': "Database connection failed: Access denied ..."}
```

Thousands of rows staged, zero written, job green because each failure is collected into a result dict and printed rather
than raised. This is #1's cousin: an empty variable produces `No scheme supplied`, a wrong password or revoked grant
produces `Access denied for user`. Both mean "nothing will be written this run". Fail on `ok == False` or on
`inserted == 0` when rows were selected — a rotated credential surfaces nowhere else in the estate.

## 12. "Possibly delisted" on a symbol that obviously is not

```
$BTCUSDT: No data found, symbol may be delisted
$STRKUSDT: ... $JTOUSDT: ... $PYTHUSDT: ...
```

BTC is not delisted. That message is the generic fallback of a price source handed a symbol format it cannot resolve
(`BTCUSDT` vs `BTC-USD` / `BTC/USDT`), so every row in that asset class stays OPEN forever. Judge by **share of the
symbol universe**, not per symbol: a handful of thin tickers missing is normal in a scanner, but the whole crypto class
missing is a resolver defect. Emit `::error` when >90% of a run's symbols return no data, or when `resolved == 0` with
open picks present.

## 13. A shared fetch artifact whose absence silently degrades every consumer

```
dashboard_data.json fetch failed — anti-overfit audit will degrade to its skip path
```

Several unrelated workflows fetch the **same** intermediate file (`dashboard_data.json` / `dashboard_payload.json`)
and, on failure, each switches to its own skip path while still concluding success. The tell is that the same
artifact-name recurs across workflows that otherwise have nothing in common — a single upstream producer is down (or
never writes), and every consumer quietly degrades. Detect by grepping the failed log family for the shared artifact name
and cross-referencing how many workflows reference it; when 3+ independent workflows show a `fetch failed` guard on the
same path, the defect is the producer, and each consumer verdict is a masked failure (its skip is not a pass). Flag the
missing input so the owner restores the producer rather than fixing consumers one at a time.

## Cadence is not staleness — but zero schedule-event runs ever is

A monthly or quarterly cron legitimately shows no recent runs; absence of runs is the schedule working. The finding is
the narrower one: `runs?event=schedule` returning **empty for the whole history** while the file still declares an
active `cron:`. Check `runs?event=schedule&per_page=1` before calling a job stale, and state which of the two you mean —
"no run since <date>" and "never fired on schedule" are different verdicts, and only the second is a defect.

---

## The rule this catalogue exists to enforce

**No workflow in the sweep asserted "I produced non-zero output".** Success was defined as "the script exited 0" in
every case, which is why nine distinct silent failures survived a green fleet. When reviewing, ask the log what it
produced (rows, picks, commits, counters), not what it exited with — and when recommending a fix, prefer the smallest
assertion that would have caught it: a preflight on an empty variable, a counter that must move between runs, or a
commit that must exist.

## Echoed source is not a failure (the inverse error)

`::error::`, `BUILD FAILED:`, `for f in failures:` inside a heredoc or an `echo` line are the GATE'S OWN SOURCE. Count
them and a clean run scores dozens of phantom errors. Strip lines that belong to the echoed script before counting; a
review that reports both "N errors" and "no failure marker" has a counting bug, not a finding.
