# Verifying a CI finding is still live — and is actually evidence

> Load this when a finding comes from a log, an evidence review, or a corpus snapshot — i.e. from anything
> that is older than the file it describes, or that was produced by a classifier rather than a reader.

## The failure this prevents

Findings mined from logs, reviews and corpora get re-reported as open after someone already fixed them, and
corpus verdicts get treated as evidence when they are only a claim. Both come from the same shortcut: **the
artefact is older than the thing it describes, and nobody checked.**

| the evidence said | the reality |
|---|---|
| a review's `No module named 'X'` | the install was added to that workflow hours earlier |
| a log's `cost model not available (using defaults)` | fixed before the report; the reporter's substring test matched the *fix's own explanatory comment* |
| "N high-confidence silent failures" | most of those workflows had been edited after the review was written |
| an `AttributeError` from a traceback | the current file already guards that shape |

## Check 1 — freshness: is the finding still describable?

1. **Read the current file; do not substring-match it.** `"token" in yaml` matches comments, including the
   comment that documents the fix. Grep proves a token exists; only reading proves what it does.
2. **Fetch the file's last commit date.** One call:
   ```
   GET /repos/{owner}/{repo}/commits?path=<path>&per_page=1   → commit.committer.date
   ```
3. **Compare to the evidence's date.** Run log → the run's `created_at`. Review → the review's own date.
   Changed **on or after** that date ⇒ the finding describes a state that no longer exists.

Do this before spending a cycle, not after someone contradicts you.

### Batch form, for a flag list

One call per workflow, then split: unchanged since before the review → live candidate; changed on/after →
presumptively stale.

**"Unchanged" is not "unfixed."** Mechanical edits (an `actions/*` pin bump, a cron de-conflict) leave a file
untouched *with respect to the defect*. Read what the commit did: if the last change was a pin bump, a
`module_not_found` flag is still open by construction.

## Check 2 — citation quality: does the cited line show the failure?

The rule "a verdict cites a run id and a log line" is satisfiable **formally** (a line is present) and
violable **substantively** (the line does not show the failure). Two tests, in order of strictness:

**a. Token test.** The cited block must contain the signature that names its class: `No module named` /
`ModuleNotFoundError` for `module_not_found`, `No such file` for `missing_file`, `401`/`403`, `404`/`410`,
`429`, `timed out`. A cited line that lacks its own class token is a misclassification — the classifier matched
prose, a source echo, or a comment that discusses the failure class.

**b. Content test — token presence is necessary, not sufficient.** The citation must also carry the detail that
makes it a failure:

| class | token proves nothing without |
|---|---|
| `traceback` | the exception line. A bare `Traceback (most recent call last):` proves an exception was **printed** — workflows catch and log exceptions as warnings routinely, so the run can legitimately be green |
| `missing_file` | an actual path that could not be opened |
| `http_401_403` / `http_404_410` | the status and the URL/call it applies to |
| `timeout` | the operation that timed out, not the word in a comment or a cached-restore warning |

Watch for citations that are **source code echoed into the log** — a `sys.path.insert(...)` line or a
`print(f'Missing files: ...')` line matches the class token while describing a fix or a check.

### Turning this into a number

For a claim like "N silent failures are published as green", each filter is mechanical and re-runnable, and
applying them in order is what makes the number credible:

1. total reviews with the verdict
2. …restricted to rows published as passing
3. drop those the review itself grades uncertain (its own confidence field, "markers only", "confirm the step depends")
4. …those whose workflow changed on/after the review date (Check 1)
5. …those whose every citation fails the token test
6. …those whose only citation fails the content test

Report the surviving list, and say which filter removed what. Do **not** promote, demote or re-classify the
underlying verdicts on your own authority — that is a product decision; the measurement is the argument for it.

## Check 3 — which step actually broke

Workflows report failure at the step that *notices*, not the step that *broke*.

Verified example: a dashboard workflow showed red on `Verify deploy freshness`. The cause was an
`AttributeError` in its generator **40 minutes earlier** — the payload was never written, so the deploy step
correctly reported a stale artifact. Reporting on the named step sends the reader to the FTP path instead of
the exception.

When a run is red:

- list **every** failed step, not the first
- find the first `##[error]` and the first `Traceback` in the log, in that order
- treat consequence-steps (freshness, deploy, notify, upload) as symptoms, not causes

A frequent causal shape worth recognising: **one optional source aborts the whole payload**, and the red badge
lands on the deploy step that then finds a stale artefact. The fix belongs at the source read (validate the
shape, default it), not at the deploy step.

## Check 4 — corpus indexes and badges are derived, not authoritative

- A derived index lagging its source files (e.g. `last_run` rows behind the per-item metadata) is staleness,
  not corruption: rebuild with the repo's own tool and confirm semantic fields (verdict/state) did **not** move
  — if they did, the index had been hand-edited.
- Compare review verdicts against what the index publishes and **print the disagreement count**; do not treat
  either side as current state.
- The file a page *fetches* may be fresher than the index it claims to derive from. Check which artefact the
  display actually reads before concluding the display is wrong.

## What to write instead of "root cause found"

`<run id> failed at <time> on <file:line>; the file was changed at <time> by <commit>, so this is either
fixed-and-awaiting-validation or still open by construction.`

That sentence is checkable. "Root cause found" is not — and neither is "N failures", without the filters that
produced N.
