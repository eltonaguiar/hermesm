# Annotation taxonomy: ranking defect classes instead of workflows

Per-workflow verdicts say *which* workflows are unhealthy. Scoring the annotations themselves says *what* is wrong, and
usually collapses N workflows into one shared bug. Do this whenever the question is "where do we get the most value
from fixing something".

## Method

1. **Collect archives first, in bulk.** Keep recent run-log zips on disk (one collector per cycle; the browser route
   for run pages and per-job logs costs no REST quota). Re-scan the local estate rather than re-fetching.
2. **Extract only runner annotations.** A line counts only if, after stripping the timestamp prefix, it starts with
   `##[warning]`, `##[error]` or `##[notice]`. Substring-counting `##[error]` over a whole log is wrong: the workflow's
   own script text is echoed into the log and matches every `print("::warning::…")` in the source.
3. **Normalise each annotation into a shape.** Strip the severity marker; replace URLs with `<url>`, hex\.sha-like
   tokens with `<sha>`, every number with `<n>`; collapse whitespace; truncate to ~150 chars. Two identical failures in
   two workflows must land on the same shape key.
4. **Aggregate three ways**: count per shape, number of distinct workflows per shape, and per-workflow counts. Also
   record, per archive, how many annotation lines it contained — a run with zero annotations is evidence too.
5. **Read the top shape's context, not its text.** Take one occurrence and print the ~20 lines above it: the
   `##[group]Run …` block names the command that emitted it, which is how a shape becomes a file path.

## Reading the result

- **One shape across many workflows is one bug,** usually in a shared script invoked by all of them. Fixing it once
  removes the estate's loudest annotation. Confirm by finding the script path in the group block, not by name-guessing.
- **A shape whose message comes from a dict/str iteration bug** is a false positive per
  `references/false-positive-audit-signals.md` — its count measures the check, not the data.
- **A bare `Process completed with exit code N`** is a masked step: the annotation tells you a step failed and nothing
  about why, so the real cause needs the surrounding lines.
- **If the message does not exist anywhere in the repo,** it comes from a script outside the sparse checkout, a
  composite action, or a reusable workflow in another repo — widen the checkout or grep the log's group block for the
  invoked path before concluding it is orphaned.

## Worked shape families (anonymous patterns, not incidents)

| shape | usual mechanism | usual fix |
|---|---|---|
| `Token preflight bypassed (HTTP 403/429: rate limit exceeded)` | preflight spends the quota it is checking | probe `/rate_limit` first; notice, not warning |
| `missing proof-protocol keys: [...]` varying per index | membership test against a dict's key names | iterate the real record list; skip non-dicts |
| `Process completed with exit code N` | masked/failed step | read surrounding lines; find the masked command |
| `Pick N missing …` / `Gainer pick N missing …` | emitted records lack the statistics needed to grade them | flag or gate upstream; ranking without `pf/sharpe/n/wr/oos_pf` is not scoring |

## Why the paired number matters

"41 lines across 3 workflows" and "41 lines in one workflow" are different findings with different owners. Always quote
count *and* distinct-workflow count, and state the archive set (`N archives, M runs carrying annotations`) so the
number is reproducible.
