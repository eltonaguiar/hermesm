# Tracing a workflow's output to its consumers

Use when deciding whether a workflow's cadence buys anything: "does this reach the dashboard, or is it writing
into a void?"

## Rules that generalize (apply even when not tracing)

1. **A negative result from a partial view is not a negative result.** A sparse checkout, a shallow clone and a
   path-limited grep each answer "not found in the paths I hold", never "does not exist". Same failure class as a
   shallow clone reporting a file as newly created, or `git merge-base --is-ancestor` returning "not an ancestor"
   on truncated history — the tool answered a narrower question than the one asked. Resolve repo-wide negatives
   with code search, then open the hit before concluding anything.
2. **Grep a filename with its extension and quotes** (`".regime_cache.json"`), never the bare stem. A stem matches
   local variables of the same name (`regime_cache: dict[str, dict] = {}` lives in every regime module) and
   inflates the count by an order of magnitude: 22 hits, 19 variables, 4 real file references.
3. **Never treat a red run as proof that nothing published.** A deploy step carrying `always()` succeeds while an
   earlier commit step fails, so the run is red and the payload still shipped. A `Verify deploy freshness` check
   proves the payload is **new**, never that content gates approved it. Redness and non-publication are different
   properties.

## The chain, and when a cut is justified

Report `file -> workflow -> consumer (path:line) -> how it is read`, not a reference count. A cadence cut requires
zero readers AND zero publishers AND no external side effect. If the only defect is cost, say **cost** — do not
dress a cost argument in dead-output language, and do not dress a missing-input defect as an unread output.

## Procedure

**1. Extract literal write targets from the YAML.**

```python
import re
for m in re.finditer(r"git add ([^\n;&|]+)", yaml_text):
    for tok in m.group(1).split():
        tok = tok.strip("'\"")
        if tok.startswith("-") or any(c in tok for c in "*?$"):
            continue                      # flags, globs, variables are not paths
        paths.add(tok)
```

Redirections (`2>/dev/null`) and heredoc text produce false paths; drop tokens containing shell operators.
Directory targets give meaningless counts — keep file targets.

**2. No literal `git add` does not mean no output.** Check for, in this order:

- a commit helper: `safe_commit_push.sh`, or a `git commit` inside a script the step calls;
- site publication: `cp <path> _site/...` — the file ships to the live host with no repo code importing it;
- a runtime fetch target: dashboards load `https://raw.githubusercontent.com/<owner>/<repo>/main/<path>` — the
  consumer is a browser, so no Python/JS import exists to find;
- an external side effect: a PHP endpoint, FTP upload, DB write. No in-repo consumer, and not dead output.

**3. Resolve consumers with full-repo code search, not a local grep.**

```bash
gh api "/search/code?q=%22path/to/file.json%22+repo:OWNER/REPO" --jq '.total_count, (.items[].path)'
```

Open each hit and read the line; classify writer / reader / publisher / doc. Only **reader** and **publisher**
count — a docs-inventory mention does not.

**4. Judge publication from step conclusions, not the run conclusion.** Read `.../runs/{id}/jobs` and print every
step that is not `success`. `failure` on the writer + `skipped` on the guards + `success` on the deploy is the
signature of an unguarded publish — usually the most important fact about that run.

## Pitfalls

- **Missing the publish path** produces a confident recommendation to freeze a live page. Always check `_site/`
  copies and browser fetch URLs before calling a file unread.
- **An inert producer is not an unread output.** A workflow that exits early every run (guard on a file that does
  not exist) writes nothing at all; that is a broken input, fixed by supplying the input or dropping the cadence.
- **Check who is meant to create the input.** If a missing file is referenced only by readers, the workflow and a
  handoff doc, the gap is documented intent with an absent artifact — report a handoff gap, not a broken workflow.
- **A consumer check that cannot see the consumers is worse than none**, because it produces a confident cut
  recommendation with a number attached.
