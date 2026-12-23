# Writing verdicts back (sheet, claim corpus, git) and verifying the write landed

The audit is worthless if the verdict does not reach the tracker, and a write you did not verify is a claim, not a record.

## Reading a Google Sheet without the API

`https://docs.google.com/spreadsheets/d/<ID>/export?format=csv&gid=<GID>` returns CSV for a link-readable sheet with a
plain `urllib` GET (send a browser User-Agent). This works when the Sheets API is unavailable and costs no quota. Use the
`gviz/tq?tqx=out:csv&gid=` form as the fallback.

**Row numbers drift between exports.** Re-export immediately before every write batch and derive row numbers from THAT
payload. Writing against a stale export silently lands verdicts on the wrong workflow - and a spot-check of one friendly
row will still pass.

## Writing cells

- Write one cell per call (`E<row>` for verdict, `R<row>` for the evidence note). Do not write a wide range: the columns
  in between hold owner state, metrics and attribution you would erase.
- The connector batches at most 10 calls per `tool_call`; plan batches of 10 and report the failure list explicitly.
- After the batch, re-export the CSV and assert every target cell equals what you wrote. Report `verified N/N`.
- Put the deciding run id AND the quoted log line in the note. A verdict note that restates the run badge is what makes a
  tracker look complete while being unverified - "parallel review: recent runs success" is not evidence.

## Claim/corpus writes when the REST quota is exhausted

The claim corpus is a git repo: `git clone --depth 1 --filter=blob:none`, write claim JSON + review markdown, commit,
`git push origin main`. This needs no REST quota at all, and is the reliable path when `gh api` returns
`API rate limit exceeded`. Rebase-retry on non-fast-forward, and note that branch deletion after a merge also needs quota -
a failed branch delete does not mean the merge failed.

**Verify a push actually landed** before reporting success:

```
git fetch --depth 5 origin main
git merge-base --is-ancestor <my-sha> origin/main && echo LANDED
```

A `push` that prints `Everything up-to-date` after a failed attempt can mean your commit was dropped by an intermediate
rebase. `merge-base --is-ancestor` is the only cheap check that distinguishes "landed" from "gone".

## Reviewing someone else's PR branch

Never quote a branch diff produced from a **shallow clone**: with no merge base, `git diff origin/main..origin/<branch>`
reports unrelated files (a small 2-file PR looks like a 100-file rewrite that also reverts other people's fixes). Verify by
reading the PR head directly instead:

```
git fetch --depth 1 origin <pr-branch>
git show FETCH_HEAD:.github/workflows/<file>.yml      # does the PR head contain the claimed change?
git show origin/main:.github/workflows/<file>.yml     # does main still contain the defect?
```

Confirm both sides before merging: the defect present on main, the fix present at the PR head. CI green is not that check -
CI cannot tell you whether the code it ran actually fixes the defect.

## Reporting numbers honestly

- Distinguish COVERAGE from EVIDENCE: "N workflows have a verdict" and "N workflows have had their log read" are
  different numbers. Keep a `log_pulled: true/false` flag per claim and quote that count when asked how much is reviewed.
- "DONE" in a tracker column written by other seats usually means "someone wrote something". Say so plainly rather than
  repeating it as verified.
- When you correct your own earlier verdict, update the claim, the sheet cell, AND write the reason - a silent flip looks
  like drift to the next reader.
