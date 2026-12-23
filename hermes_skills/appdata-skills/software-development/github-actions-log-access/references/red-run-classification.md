# Classifying a red run before you diagnose it

Use this once a run is confirmed red and you are about to explain WHY. The point is that most red
runs on a busy repo are not defects in the workflow you are looking at, and reporting them as such
overstates the defect count by roughly 4x. A measured pass over 14 still-red workflows split into:
4 stale-runner-workspace, 4 exit-by-design, 2 geo-blocked data source, 2 database throttling, 1 real
workflow defect, 1 real gate finding, 2 unexplained. Three of fourteen were defects of their own.

## Ladder (cheapest first, stop when the cause is named)

1. **Run page `## Annotations`.** `/actions/runs/<id>` lists `job -> message` rows. A message like
   `HARD_STOP sources detected`, `claude CLI not available` or `scheduled run is dry-run by default`
   IS the cause and needs no log. A bare `Process completed with exit code N` is not.
2. **Failing job page log.** Open `/actions/runs/<id>/job/<jid>` and read the rendered log (see the
   `browseros-neo-mcp` skill for the strip-the-anchors regex). Take the step header before the last
   exception, not the tail of the page.
3. **Only then** reason about the code, and read the file at the RUN's head sha, never at `main`.

## The discriminator that matters: "file not found" is usually a stale workspace

A CI error of the form
`python: can't open file '<workerdir>/<path>': No such file or directory`,
`FileNotFoundError: ... '<path>'`, or `cd: <dir>: No such file or directory`
**is not evidence the path is dead in the repo.** Check the file at the exact commit the run used:

```bash
git -C <repo> cat-file -e <run-head-sha>:<path>   # rc 0 = the file was in that commit
```

- File present at the run's sha + absent from the workspace = **stale/partial self-hosted checkout**.
  The tell in the log is a workspace path under a self-hosted runner
  (`/home/<user>/<runner>/_work/<org>/<repo>/<repo>/…`), especially when the step's own
  `actions/checkout` line reported success a few steps earlier.
- File absent at the run's sha = a genuinely dead reference; fix the workflow.
- Take the sha off the run page (`/commit/<sha>` link), do not assume it equals `main`. Checking
  `origin/main` is the wrong test and produces the wrong verdict in both directions.

Fix directions, in order of payoff: pin `runs-on` to a literal hosted image for anything that does not
need the pool; wire the repo's workspace-recovery composite action as the first step after checkout on
jobs that must stay self-hosted; add a preflight that fails loudly
(`test -f "$GITHUB_WORKSPACE/<path>" || { echo "::error::workspace stale after checkout"; exit 78; }`)
and use `cd "$GITHUB_WORKSPACE/<dir>"` instead of a bare relative `cd`.

## Red-by-design: a signal is not a failure

Anchoring on `Process completed with exit code 1` hides that the script chose to fail. Recognise and
report these as SIGNAL, with the finding, not as broken CI:

- **Alerting monitors that exit 1 when they find problems** (health checks, drawdown/source monitors).
- **Dry-run-only schedules** (`scheduled run is dry-run by default: N rows would be resolved but
  nothing was written`) — a job that refuses to do its work and then fails.
- **Validation verdicts** (`returns failed statistical validation (1/4 checks)` with the metric beside
  it) — a result about the data, not the runner.
- **Missing optional tooling** (`<cli> not available in this runner`) — should skip, not fail.

Fix direction: red must mean "something broke". Advisory jobs `exit 0` with `echo "::warning::<finding>"`
and raise a deduped issue for anything a human must act on; a dry-run schedule should exit 0 and state
its mode in the job summary. Say explicitly in the report that the alert WORKED — otherwise a reader
counts it as a defect and later "fixes" the alarm away.

## HTTP status classes on data sources

- **451 (and often 403) from a market-data API is a geo-block, not a code defect.** Binance answers 451
  to US-hosted hosted runners; the log reads `all endpoints failed for <SYMBOL>: ['https://api2…: HTTP
  Error 451', …]`. Fix by provider fallback (Binance -> Bybit -> OKX -> Coinbase -> Kraken, first 200
  wins) and treat geo-blocked as SKIP; pin to a non-US runner only when the source is genuinely required,
  and note why in the workflow so nobody "fixes" it back.
- **`Ping: HTTP 200` followed by per-target `Connect fail` is throttling, not credentials.** A shared
  MySQL host that answers the ping and then drops connections is hitting a connection-count limit — the
  same credentials work for the targets that did export. Fix with explicit `connect_timeout`/
  `read_timeout`, retry with backoff, `continue-on-error` per target, alarm only when ALL targets fail,
  and stagger schedules so sibling jobs do not hit the host in the same minute.

## A gate catching a real defect is the good outcome

`1 NEW blocking violation(s)` naming another workflow (e.g. "gate-shaped step swallows failure") is the
gate doing its job. Fix the offending step; never baseline it away. Distinguish it in the report from
the classes above, or the one honest red gets lost among the noise.

## Report shape

Give, per workflow: run id, failing step name, the one line that proves it, the CLASS, and the fix.
Lead with the split ("N of M are defects of their own — the rest are stale workspaces / by-design /
geo-block / throttling"), because a flat list of 14 reds reads as 14 bugs. When a step's text could not
be captured, say so as an explicit gap with the step name — never infer a cause from the job name.
