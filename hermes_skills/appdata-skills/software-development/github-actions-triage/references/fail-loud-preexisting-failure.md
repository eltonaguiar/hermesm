# Fail-loud change surfacing pre-existing server-side failure

## Pattern

A workflow change that makes a gate **fail-loud** (removes `continue-on-error`, adds `::error::` on failure, or flips a step from optional to required) can surface a **pre-existing server-side failure** that was previously masked. The run goes red, but the defect is not in the code change — it is a server endpoint that has been broken for months/years.

## Correct response

1. **Do not revert the fail-loud change.** The primary health gate must stay strict — a masked failure is worse than a visible one.
2. **Classify the red step**: is it the primary health signal (the real gate), or a secondary/maintenance task?
3. **Downgrade the dead secondary task to a visible `::warning::`** with `continue-on-error: true`.
   - This keeps the primary gate strict (fail-loud)
   - Makes the dead endpoint visible in annotations (not silent)
   - Passes the repo's lint-masking gate (which requires `::warning::` when `continue-on-error: true` is present)
4. **Document the server-side defect** separately (issue, note) for later repair.

## Example from findtorontoevents_antigravity.ca

- **Workflow**: Spike Scanner (`spike-scanner.yml`)
- **Change**: #2324 made `Trigger Spike Scan` fail-loud (`exit 1` on non-`ok:true`)
- **Result**: Primary scan (`spike_scanner.php?action=scan`) returned `ok:true` (200) — **health gate passes**
- **Secondary step**: `Trigger Pattern Build` (`pair_fingerprint.php?action=build`) returned HTTP 500, empty body
- **Server history**: `last_build` stuck at 2026-04-30; endpoint broken ~7 months
- **Fix** (PR #2392): Keep `Trigger Spike Scan` strict; change `Trigger Pattern Build` to `continue-on-error: true` + `::warning title=pair_fingerprint build failing server-side::Build returned no ok:true...`
- **Outcome**: Workflow green; dead secondary visible as warning; real health gate strict

## Empty response body from the PRIMARY step = a server-side fatal, not an auth failure

A fail-loud change on the primary step can also surface a fatal **inside** the endpoint, not a dead
secondary. The tell is the body itself:

- **Empty body, returned in ~1 second** (`spike_scan: ` with nothing after, echo happened 1.1 s
after the step start) is a server-side PHP fatal — `error_reporting(0)` / `display_errors=0` turns the
fatal into an empty 500. It is NOT a timeout (would take the full `--max-time`) and NOT an auth
failure (a wrong key returns JSON `{"ok":false,"error":"Unauthorized"}`, HTTP 200).
- **Redirect the workflow message.** The step's own `::error::... Reconcile secrets.LIVE_MONITOR_KEY`
text is now wrong/misleading for this failure — it sends the reader down the secrets path.
- **Compare the two hosts' PHP before suspecting the code logic.** `curl -sI <host>/<endpoint>` returns
`X-Powered-By: PHP/8.3.37` on one host and `PHP/5.2.17` on the other in this estate. The same PHP file
can work on 5.2 and die on 8.3.
- **A green response on the old host can be a no-op**: if its `file_get_contents` fails
(`allow_url_fopen` off), the scanner returns `ok:true` with `"errors":["No crypto data source available"]`
and `scanned: 0` — the crash line never executes, so a deliberate `ok:true` is not proof of work.

### PHP 8 landmines to grep for in the scan path

1. **`mysqli_report` default flipped in PHP 8.1+.** Without `mysqli_report(MYSQLI_REPORT_OFF)` every SQL
error throws `mysqli_sql_exception` instead of returning false. Sibling endpoints (`db_connect.php`,
`pair_fingerprint.php`) may already call it while the crashing endpoint (`spike_scanner.php`) does not.
Add the same `if (function_exists('mysqli_report')) { mysqli_report(MYSQLI_REPORT_OFF); }` after the
requires — it is the parity fix.
2. **`$stmt->bind_param(...)` args are by-ref.** Passing a literal string (`'CRYPTO'`) is a PHP fatal
`Cannot pass parameter by reference`. Grep for `bind_param` call sites that quote a value instead of
passing a variable; a duplicated bind right below the good one (same field list, one with a literal
one with `$cls`) is the fingerprint of a leftover fix.
3. **The crash is gated on a data condition** — spike detection (`vol_ratio >= 1.5` etc.) only runs when a
spike fires. Stale baselines (last scan months ago) make the ratio huge, so **every** run hits the fatal;
that is why the failure is 100% from the commit that exposed it.

### Diagnosis sequence (cost: ~10 calls)

1. `gh run view <id> --log-failed | grep -E 'spike_scan|error'` → confirm body empty vs Unauthorized.
2. List the workflow's runs and find the **last success** and **first failure** (`--limit 100`, sort by
`createdAt`). Note the head shas; `gh api repos/O/R/commits/<sha>` to check the commit between them.
3. Compare commits: a workflow-logic commit (blind `curl -fsS` → body check) at the same minute is the
"fail-loud made a latent failure visible" signature; a data-only commit right before the failure is a red herring.
4. Pull the endpoint's PHP source from the repo (`gh api contents/<path>` + base64) and read the
**auth section** (`_require_key` returns JSON, never empty) to confirm empty body ≠ auth.
5. Fetch `X-Powered-By` from both hosts; diff the code paths that fire only on the newer host.

## Why this matters

- Reverting to `continue-on-error` on the primary gate masks real regressions
- The repo's `lint-masking` gate rejects silent `continue-on-error` (requires `::warning::`)
- A visible `::warning::` alerts on the dashboard without failing the monitor
- Server-side endpoint repair is a separate task (often needs cPanel/host access)

## Detection checklist

When a new fail-loud run goes red:

1. Probe the endpoint directly on **both hosts** (this estate has torontoevent.net/GoDaddy and findtorontoevents.ca/50webs — they diverge)
2. Check `last_build` / timestamp in the response — if stuck months ago, it's pre-existing
3. Compare the failing run's `head_sha` vs `origin/main` — may be a stale run already fixed
4. If primary endpoint is 200/ok:true and secondary is 500/empty, classify as "fail-loud surfaced pre-existing dead secondary"
5. If the primary endpoint returns an **empty body in <2 s**, suspect a PHP fatal: fetch `X-Powered-By` per host, read the endpoint PHP (auth paths return JSON; fatal paths return nothing), grep the scan path for PHP 8 issues (`mysqli_report`, literal `bind_param`).

## Related

- `references/silent-green-defects.md` — green runs hiding errors
- `references/masked-step-failures.md` — `continue-on-error: true` masking failures
- `references/failing-gate-reproduction.md` — reproducing a failing gate locally
