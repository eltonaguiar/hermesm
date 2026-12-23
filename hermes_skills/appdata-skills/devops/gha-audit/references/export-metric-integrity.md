# Export metrics and output chains: two ways a green number lies

Two audits this corpus keeps needing: "how often does this actually fail" and "does what it produces reach
anyone". Both can be answered wrongly with data that looks authoritative.

## 1. A usage export's `failure_pct` counts CANCELLED runs as failures

The export has no notion of "superseded by a newer push", so on a repo committing every few minutes
supersession is the largest single contributor to what looks like failure. Every metric derived from it
inherits the error.

**Measure it yourself, per workflow:**

```bash
gh api "/repos/{o}/{r}/actions/workflows/{wf}.yml/runs?per_page=100&branch=main" \
  --jq '[.workflow_runs[]|.conclusion//"running"]|.[]' | sort | uniq -c
```

then quote `failures / completed runs on <branch>, <window>`. Never quote the export's `failure_pct`
without saying cancelled runs are inside it.

**Two derived metrics break, in opposite directions:**

- **Priority quadrant** ("fails a lot AND runs often → review first") promotes the *busiest*, not the broken.
  Measured on one corpus: of four Q1 rows, three measured **4–8%** true failure against exported 11–15%, and one
  measured **23%** (exported 61%). Re-derive the quadrant from measured rates before spending a review cycle on
  it; correct the stored quadrant field and record the window so the relabel is auditable, not unexplained.
- **`wasted_minutes = failure_pct × minutes`** is an upper bound, sometimes by more than half. Measured: a
  headline 11,686 min fell to ≈4,945 when the top-10 contributors (96% of the total) were recomputed — one
  workflow alone was overstated by ~5,300 min.

**The correction is not uniformly downward.** A row exported at 2.13% measured 6.0%, so its true waste was
~2.8× the published figure. Report rows that move up as well as rows that move down, or the correction reads as
a campaign to make numbers smaller.

**State the window mismatch.** Minute totals come from the export's window; failure rates come from the last
N runs today. Applying one window's rate to another's minutes is an order-of-magnitude correction, not an
exact recompute — say that in the artifact instead of implying precision you do not have.

## 2. `workflow → file → reader`: a green producer is not a valuable producer

A green job proves the process exited 0. It says nothing about whether the number reached a page. For any
workflow whose output is supposed to be consumed (signal, pick, reconciliation, audit), resolve three links:

1. **What does it write?** grep the stored `workflow.yml` for `.json` paths and `git add` targets.
2. **Does that file exist on the default branch?** contents API; a 404 means it never left the runner.
3. **Who reads it?** `search/code?q="<basename>" repo:{o}/{r}` (one call, returns paths) and drop the writer,
   the workflow, and prose reports from the hit list. Docs and `.planning/` mentions are not consumers.

Three distinct defects, three different fixes:

| shape | evidence | fix |
|---|---|---|
| **empty producer** | file exists, many consumers, content is `{"picks": [], "total_active": 0}` | generate something, or stop the green run |
| **orphaned file** | file exists, **zero** non-writer readers | wire a consumer, or stop writing |
| **uncommitted** | 404 on main; only its own writer names the path | commit it, or `upload-artifact` |

Measured shapes from one corpus: a picks producer with **20** consumer references (a watchdog, a feed-health
monitor, a backfill script) emitting an empty list; a reconciliation file with a 9.9 KB body and **0** readers;
an audit JSON that 404s on `main` while its log reports 668 orphaned rows that then expire with the log.

**Rule:** a green workflow whose output has no reader is indistinguishable from one that does nothing — except
it costs runner minutes and leaves a log a later reader may mistake for evidence. "It ran successfully" is not
an answer to "is it providing value"; the chain is.
