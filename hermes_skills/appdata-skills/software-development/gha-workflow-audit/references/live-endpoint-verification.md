# Verifying what a live endpoint actually does (behind a green workflow)

Use when a workflow step is green but the endpoint it calls may be returning nonsense
(`ok:true` with zeros, a frozen field, a count that looks too small). The response is a claim;
only running the repo's own code against a real payload settles it.

## 1. Get the deployed source, not the response

```
gh api repos/<owner>/<repo>/contents/<path> --jq .content   # base64, pad it: s += '=' * (-len(s) % 4)
```

Also pull the branch version you are proposing (`raw.githubusercontent.com/<owner>/<repo>/<branch>/<path>`)
so you test the code you will actually ship.

## 2. Borrow a portable runtime instead of guessing syntax

PHP example (works offline, no install, no admin):

1. `curl -sL https://windows.php.net/downloads/releases/` and regex the directory listing for
   `php-8\.\d+\.\d+-nts-Win32-vs\d+-x64\.zip`. **Hardcoding a version 404s** — the releases dir only
   keeps the newest patch of each minor. Pick the newest 8.x nts x64 entry from the listing.
2. Unzip to scratch, then write a `php.ini` next to `php.exe`:
   `extension_dir="<dir>/ext"` + `extension=curl` / `extension=openssl` / `extension=mbstring`.
   The Windows build ships `ext\php_curl.dll` but enables nothing by default; without the ini,
   `php -m` has no curl and network calls silently fail.
3. Lint: `php -c <ini> -l <file>` before anything else.
4. Test the real functions: regex-extract each function body out of the file
   (`r'function name\([^)]*\) \{.*?\n\}'`) into a scratch script, and stub the one dependency you
   cannot run (e.g. `fetchWithFailover` returning a canned upstream payload). You are testing the
   shipped body, not a copy of it.

## 3. Distinguish a cache hit from a stub

A tiny `elapsed_sec` (0.01–0.03) is the classic "this must be a no-op" false inference. Grep the
source for caching first: a `sys_get_temp_dir()` file with a 300 s TTL makes repeat calls return in
~20 ms with real data. Call the endpoint twice a few minutes apart and compare — a cached result
repeats byte-for-byte; a stub returns zeros every time.

## 4. Before saying a count is wrong, recompute it from the live payload

Download the upstream JSON and apply the code's OWN constants:

```
curl -s -o cc.json https://api.<venue>/public/get-tickers
# then filter with the exact MEME_KEYWORDS / TIER1_MEMES arrays read out of the PHP
```

If the recomputed number equals the number you thought was broken, the count was right and your
assumption was wrong. This check has already overturned a "should be hundreds" claim (it was 6,
correctly, because the venue lists six matching spot pairs). Report the correction, don't quietly move on.

## 5. Fixing a key can expose a formula bug — test across the thresholds

After a lookup fix, run the patched function against several canned payloads that straddle the
decision boundaries (here: `open` values producing −7.8 %, +0.8 %, +7.3 %) and assert the regime
changes. A single test hides a value pinned at an extreme: `p[1] * 100` looked fine once the key
resolved and yielded 9,200,000, pinning the state at `bull`. Validate that the *field semantics*
match the arithmetic (`p` was a 24 h VWAP price, not a change; `(close − open) / open` was correct).

## 6. Prove cache isolation empirically

For a "shared cache key" bug, do not argue from the diff. Start a local HTTP server that answers two
paths differently (`python -m http.server` subclass, or `socketserver`), call the real function with
two different URL sets, then list `sys_get_temp_dir()`: two distinct cache files and no
cross-contamination is the proof.

## 7. Verify on the deployed target

Static proof is not deployment proof. Dispatch the run that performs the deploy
(`gh workflow run <wf> -R <repo> --ref main -f action=full`) where the workflow gates its deploy
step on a specific schedule or input, wait for the run to complete, then re-call the live endpoint
and quote before/after numbers. "Regime `change` went 0 → −2.85 %, coins 6 → 13" is a result;
"php -l passes" is not.

## 8. Success is not the same claim as "persisted"

A handler that wraps its write in `if ($db)` / `if ($conn)` returns `ok:true` when the handle is
null: the insert is skipped and the response is byte-identical to a real write. So:

- **A green step is unproven until the response proves persistence.** Add a
  `db_recorded` / `persisted` / `rows_written` field and re-call. `false` is the finding. Instrumenting
  that one flag is the minimal fix: it converts a silent false success into a visible one on every
  future run, which is worth shipping on its own even before the underlying fault is solved.
- **Diagnose a frozen stats field by comparing what each endpoint WRITES against what it READS.**
  `grep -n 'INSERT INTO\|FROM '` on both files. A pair where the scanner writes
  `meme_signals`/`meme_scanner_log` while the stats step reads `mc_winners`/`mc_scan_log` can never
  agree — no credential, retry or backfill fixes that; one side has to move to the other's tables.
  An `Unknown column 'x' in 'field list'` on the stats read is the tell that the tables were never
  provisioned where the endpoint now connects.
- **Check whether a "frozen" timestamp only advances on certain rows.** A `last_scan` that moves only
  when a winner is inserted is "last winner time", not "last scan time" — confirm by running a scan
  that records nothing and watching the field not move, before calling the writer broken.

## 9. A changed error message is proof of progress

Fixing one layer moves the failure to the next. Quote the transition as the evidence a fix landed:
`Database connection failed` → `SQLSTATE[42S22] Unknown column 'status'` proves authentication now
succeeds and the remaining fault is schema. State that plainly in the PR rather than framing a
still-failing endpoint as the fix having failed.

## 10. Credentials may live in a file, not the environment

On shared hosting `getenv('DB_PASSWORD')` often returns nothing while the neighbouring working
endpoint authenticates fine, because that endpoint resolves credentials from a `.env` file — walking
up parent directories from the script plus one known sub-path. Port the working resolver verbatim
(rename it so both files can be included in one request without a redeclare) instead of inventing a
new config path, and unit-test the resolver against a temporary `.env` beside the test script.

## 11. A rejected payload is a contract mismatch — read the endpoint's own shape

Symptom: a green job logging `POST <action>: Error — Missing <x> data` on every run. The server is
rejecting the request body, so treat it as a contract question and read the contract rather than
inventing fields.

1. **Reproduce the rejection with the exact body the code sends.** If it returns
   `{"ok":false,"error":"Missing market data"}` at HTTP 400, the shape is wrong, not the credential
   and not the network.
2. **Do not guess field names.** Adding plausible flat keys (`source`, `computed_at`, an extra metric)
   to the rejected body usually returns the *same* error — that is the signal to stop guessing. A
   sibling script sending those keys proves nothing about where they must sit in the tree.
3. **Read the shape the API itself serves.** The matching read action (`?action=get_regime`) returns
   the object the service expects back, e.g.
   `{"regime":{"market":{…},"macro":{…}}}`. The nesting is the requirement; the error message names
   the missing child (`"market"`) literally.
4. **Confirm the shape with the endpoint's own current values.** Re-POST the object you just got back,
   unchanged. Success (`{"ok":true,…}`) proves the shape while making the write a **semantic no-op** —
   essential when the table drives live behaviour (position sizing, routing). Never probe a stateful
   production endpoint with invented values: a "successful" probe that writes `regime=bull, 0.55` into a
   live sizing input is a worse outcome than the bug you were fixing.
5. **Merge, do not replace.** The client usually knows only two or three of the fields
   (`hmm_regime`, `hmm_confidence`). Posting just those blanks the rest (`hurst`, `composite_score`,
   `strategy_toggles`) — fixing one silent failure by silently degrading its neighbours. Read the current
   object, update your keys inside it, post the whole thing back.
6. **Test the payload, not the connection.** Stub the post/read helpers and assert on the dict: nested
   container present, no flat keys left over, my values applied, sibling fields preserved verbatim, and
   the fallback path (read failed) still posts a well-shaped object. `py_compile` proves nothing here.

Same family, different script, stays unfixed until probed separately: `Missing sizing data` from the
sibling action is not evidence that it shares this contract — give it its own round.

## Reporting rules

- Never describe the endpoint's claim as fact in an issue ("a 0.019 s all-zero stub") before testing
  it; when a claim turns out wrong, post an explicit correction section on the same issue.
- Separate what you measured from what the file's comments assert (a workflow comment claiming
  "10–18 min checkout" is a citation, not a measurement).
