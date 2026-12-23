# Reviewing one scheduled workflow: the four dimensions the owner asks for

A verdict alone is not the deliverable. The sheet owner needs, per workflow: **did you pull the run log**, what the
**performance** was, whether **caching** is right, and whether there were **skipped runs**. Report all four even when the
answer is "nothing wrong" — an empty dimension reads as an unasked question.

## 1. Pull the run log (non-negotiable)

```
gh api repos/$REPO/actions/workflows/<file>.yml/runs?branch=main&event=schedule&per_page=20 \
  --jq '[.workflow_runs[]|{id,conclusion,created_at,updated_at,run_attempt}]'
gh api repos/$REPO/actions/runs/<id>/logs > /tmp/<id>.zip    # then read the files inside
```

A rendered Actions page gives conclusion and duration but **no log text**. If quota forces a browser fallback, record the
verdict as `INSUFFICIENT_EVIDENCE` and say the log was not read — never upgrade a page-read to `GREEN`.

## 2. Performance

Duration = `updated_at - created_at` of the reviewed run; report it with `run_attempt`. `attempt > 1` means the run was
re-executed and the wall-clock number is not the job's real cost. Nothing near `timeout-minutes` → say so explicitly
("no performance defect") rather than omitting the dimension.

## 3. Caching — check the installs before calling a missing cache a defect

Two facts decide it: does the workflow install Python packages at all, and what does it install?

```
gh api repos/$REPO/contents/.github/workflows/<file>.yml --jq .content | base64 -d | grep -E "setup-python|cache:|pip install|actions/cache"
```

- **No pip installs** → "N/A, correctly uncached". Reporting this as a defect is wrong and wastes the owner's time.
- **Small pure-Python installs** (`requests`, `pymysql`, `beautifulsoup4` alone) → low value; say so.
- **Wheel-heavy sets** (`pandas`, `numpy`, `scipy`, `scikit-learn`, `xgboost`, `lightgbm`, `pyarrow`, `matplotlib`,
  `torch`) → a real win, 30-90 s per cold run. Name the heaviest wheel so the owner can rank the fix.
- Correct setup is `actions/setup-python` with `cache: 'pip'` plus `cache-dependency-path`. `actions/cache` over
  `~/.cache/pip` is the equivalent fallback; an `actions/cache` step with no pip path is not pip caching — check the path.

Rank cache findings by absolute minutes saved, not by how easy they look: a 16-minute retrain installing xgboost +
lightgbm + sklearn outranks a 1-minute job installing requests.

## 4. Skipped runs

Count conclusions across the last 20 `event=schedule` runs. Distinguish:

- `skipped` / `cancelled` on the schedule path → a real signal worth a comment.
- `push`-event runs with **0 jobs** → the zero-job class, not this workflow failing. Never count them against it.
- Fewer than 20 schedule runs returned → the cron is slow (weekly/monthly) or the workflow is young. Say which; do not
  report it as staleness.

## 5. Hand the result over as a paste-ready table

The reviewer rarely owns the sheet. Emit tab-separated rows the owner can paste, with a per-row comment that names what
was actually observed:

```
Workflow\tStatus2\tVerdict\tRun id\tDuration\tCaching\tSkips(last20)\tLog pulled\tSuggested comment
```

Rules for the comment column: it carries the quoted log line that justifies the verdict (counts, commit sha, the error
string), the caching call, and one flag if there is one. "Looks good" is not a comment. If a run legitimately produced
nothing, say what the nothing was (`Scan complete: 0 picks from 40 symbols`) — that is a better comment than GREEN.

## Pitfalls that cost a re-review

- **Slug ≠ filename.** A workflow file may keep mixed case (`rapid-validation-CLAUDECODE_Feb152026.yml`) while the corpus
  slug is lowercased. GitHub's workflow-runs API is case-sensitive on the path, so a lookup built from the slug returns
  **404** and looks like "never ran". Resolve slug → exact filename from the repo tree before concluding no runs exist.
- **Echoed source is not evidence.** Inline gates print their own failure branches (`BUILD FAILED:`, `::error::...`,
  `|| echo "... failed"`). Grep hits on those strings are source text. Confirm a failure by the annotation/last line, not
  by the presence of the word.
- **A green badge with a failed payload is the most common silent failure.** Shapes seen repeatedly: `ok: true` alongside
  `steps: ["Schema: FAILED", ...]`; a server answering `Status: FAILED` that the job prints and never inspects;
  `if-no-files-found: ignore` on the step whose artifact *is* the deliverable; `|| true` on a keyed API call.
- **"No changes to commit" hides two different facts** (nothing changed vs the commit failed) when the commit line ends in
  `|| true`. Flag it; do not silently call it green.
