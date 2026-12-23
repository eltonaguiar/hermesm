# False-success: benign vs real signal table

Grep the log of a run whose conclusion is `success`. Classify each hit before flagging. (Metric fail%/long runtime OVERSTATES defects — confirm with a log signal.)

## BENIGN (do not flag)
| signal | why |
|---|---|
| `Nothing to push — local HEAD matches origin/main` | no changes to commit; expected |
| `Updating files:  NN% (x/y)` | git checkout progress; `404` inside `34048` falsely matches a bare `404` — never grep bare `404` |
| message starts with `#` AFTER stripping the leading `YYYY-MM-DDTHH:MM:SS.fffffffZ ` | script source echoed into the log |
| `echo "…"`, `|| echo …`, `::warning::…` | shell echoing literals |
| `##[warning]Import returned HTTP 404` when the step recovers | warned, not failed |
| a FEW Yahoo `HTTP Error 404: {"quoteSummary":…Not Found}` | per-symbol miss, handled |
| Binance `HTTP 451 (geo-block)` WARNING, a few | upstream block, handled |
| `All Binance endpoints failed, trying CoinGecko fallback` | by-design fallback; run continues on an alternate source |
| `SKIP <thing>` / `[SKIP]` / `-- SKIP supports …` | a check intentionally skipped |
| core step shows `skipped` in the job's step list | the run never executed it — see below |

## A skipped core step is the finding (gated green runs)

A workflow can conclude green forever while never doing its real job when the central work step
is gated by a schedule/input/`if:` condition. With meme-scanner-v2 the `Scan` step was SKIPPED
on run after run (only the separate deploy + health-check path executed), so the workflow looked
healthy while scanning was broken — the one run that actually attempted a scan failed with `Invalid
key`. Rules:
- Read step-level conclusions, not just the job/run verdict. A job concluding success with its
  core step `skipped` is a non-firing workflow, not a green one.
- Distinguish the transport path (deploy + health-check) from the work path (scan/ingest/
  backtest). Transport success does not evidence the work step.
- Report the skipped capability itself; do not parse a gated step's absence of error as health.

## First-run failure vs recurring defect — retry before filing

When a workflow's first run fails (e.g. FTP deploy exit 100), check whether the run self-healed
before filing. GitHub re-runs and the workflow's own retry can succeed minutes later; the
conclusion flips. Verify the failing run's job steps restarted and completed success (step
`started_at` newer, final conclusion success) before treating the failure as recurring. A
 transient upload failure that resolves on retry is a data point, not a defect — flag it only if
it recurs across independent runs.

## REAL (flag as false-success)
| signal | remediation |
|---|---|
| `…: line N: <tool>: command not found` for a needed binary | fix path/PATH; fail the step on command-not-found |
| `fatal: pathspec '<path>' did not match any file(s) known to git` | generate file before add / fix path; fail on pathspec error. RECURS (4+ seen) via shared `git add <file> || true` — fix the helper, not each workflow |
| `could not create workflow dispatch event: HTTP 422: Cannot trigger a 'workflow_dispatch' on a disabled workflow` | dispatching a disabled workflow fails silently (step exit 1, job green); repoint to the enabled workflow / re-enable and fail on 422 |
| `line N: None: command not found` or `line N: -: command not found` | a Python value (`None`/`-`) interpolated into bash ran as a command and was swallowed; quote/validate the value and fail on non-zero |
| `fatal: No url found for submodule path '<p>' in .gitmodules` | add URL or remove submodule; don't swallow init failure |
| `All <x> endpoints failed` then `No data retrieved. Exiting.` yet green | fail-loud / degraded status instead of exit 0 |
| `Traceback (most recent call last)` inside a green run | bubble exception into step exit code; check downstream output empty? |
| sklearn `ValueError: y contains 1 class after sample_weight trimmed` | skip training when label slice has <2 classes |
| green run reporting `Synced 0 …` / `0 picks` / `0 rows` after a fetch/command error | zero-output on success = defect |
| LARGE counts of handled misses (`quoteSummary` 404 ×200+, `price fetch failed` ×1000) | heavy data degradation on exit 0 — lower priority than hard errors but flag |

## A dead external endpoint hides inside per-item retries

A green job can be scanning nothing at all because the vendor hostname stopped resolving. The tell is a
repeated per-item error naming the same host:

```
Scanning SOLUSDT (index 0)...   [ERROR] DLOB /l2: HTTPSConnectionPool(host='dlob.drift.trade', port=443):
                                Max retries exceeded with url: /l2
Scanning BTCUSDT (index 1)...   [ERROR] DLOB /l2: ... (same)
... 10 lines, one per market ...
Active picks: 0
```

Ten identical lines describe **one** dead host. Classify it by resolving the name, not by reading the
exception (requests wraps DNS failure as "Max retries exceeded", which reads like a timeout):

```python
socket.gethostbyname(host)          # gaierror  -> the name does not exist
subprocess.run(["nslookup", host, "8.8.8.8"])   # no answer from a public resolver confirms it
```

- **NXDOMAIN = the endpoint is gone.** Not rate limiting, not geo-blocking, not a runner-IP problem. Compare
  against sibling hostnames of the same product (`drift.trade`, `app.drift.trade` resolving while
  `dlob.drift.trade` does not) to show the vendor is alive and only that service disappeared.
- **Do not invent a replacement URL.** Repointing a constant at a guessed API swaps a visible failure for a
  silent one. Fix the reporting, then file the endpoint decision (find the vendor's current API, or retire the
  source) as an owner action.
- **Collapse the failure to one line.** Resolve the host once per process; on failure print a single
  `[SKIP] <host> does not resolve (<err>) — <source> unavailable for this run` plus a
  `::warning title=<source> unreachable::`, return `None` for every later call, and issue **no** HTTP requests.
  Expose the reason (`<source>_unavailable_reason()`) so the caller can record it. Before: 3 retries x N items
  against a NXDOMAIN; after: one DNS lookup and one line.
- **Pin it with tests in both directions.** Dead host: exactly one `[SKIP]`, zero `requests.get`, one DNS
  lookup, reason populated. Reachable host: the request still runs and the JSON parses, reason `None` — a
  guard that disables a live source is a worse defect than the noise it removed.

## Detection hygiene
- Strip the leading ISO timestamp from each message FIRST, then test the leading char for `#`. Anchoring `^#` on the raw line fails because it begins with the timestamp — the #1 cause of false 'false-success' flags.
- Use `Error 404` / `HTTP 404`, never a bare `404`.
- Verify a suspected defect against the YAML / surrounding lines before flagging.

## Systemic patterns (fix once, not per-workflow)
- `git add <generated-file> || true` → pathspec error when the file is missing; the artifact is silently skipped and the run stays green. Recurred across deploy-, live-, and stats/optimizer workflows. Fix the shared commit helper: assert the artifact exists, fail-loud on a pathspec error. Several workflows showing the SAME pathspec error is the evidence it is systemic, not N independent bugs.
