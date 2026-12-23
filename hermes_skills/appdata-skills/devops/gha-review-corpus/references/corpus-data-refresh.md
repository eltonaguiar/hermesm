# Refreshing the corpus's live state and the page it renders

The corpus has three layers and they update in one direction only:
`WORKFLOWS/<slug>/meta.json` → `INDEX.json` → `data/workflows.json` (what the page renders).
Skipping a layer publishes old numbers under a new timestamp, which is worse than publishing nothing.

## Order of operations (each verified)

1. **Live state, batched** — `python tools/scheduled_live_state.py`. Pages the repo's scheduled runs 100 at a
time (~41 pages for ~350 workflows, ~80 s), keeps the newest run per workflow, and writes
`meta.json.last_completed_run` plus `reports/scheduled-live-state-*.{md,json}`. It is the only step here that
spends API calls. It only matches workflows that appear inside the runs window, so a row that keeps an older
timestamp means **not in sample**, not "no failures" — label it that way.
2. **Any live data you pulled yourself** gets written into the same `meta.json` field, one write per slug.
There is no path from your JSON into `data/workflows.json` except through `meta.json`.
3. **Rebuild the index** — `python tools/build_index.py --repo-dir eltonaguiar/findtorontoevents_antigravity.ca`.
`--repo-dir` is the **corpus directory that holds `WORKFLOWS/`**, not the repo root and not a target-repo
checkout. A wrong argument exits 1 (`… has no WORKFLOWS/ directory - pass --repo <owner>/<repo> as stored in the
corpus`); forcing a root build writes an empty `INDEX.json` beside the real one.
4. **Regenerate the page data** — `python tools/refresh_page_data.py --write`, with **no `--root`**: the default is
already the repo root, and passing the corpus dir doubles the path into
`<corpus>/eltonaguiar/findtorontoevents_antigravity.ca/INDEX.json` → `FileNotFoundError`.
5. **Gate it** — `tools/check_verdict_consistency.py` (fast, compares page/index verdicts) then
`tools/validate_corpus.py` (~110 s, parses every JSON in the tree). Both are cheap compared to being wrong.
6. **Commit, then verify remote** — after pushing, `gh api repos/O/R/commits/main --jq .sha` and compare with your
commit. "Push exited 0" is not the same as "main moved".

## Changing a verdict

A verdict change is three files, in this order: `meta.json` (`verdict`, `verdict_note`, `reviewed_at`), a
`reviews/<slug>/…md` that cites the failing run id and quotes its log line, then the rebuild+gate steps above.
Write the note so it survives the next re-run: state the run id, the quoted line, and what a *passing* run must
print instead. Re-running `build_index.py` after the note is what moves the published counts.

## Pitfalls that cost a cycle each

- **`meta.json` edits are invisible until `build_index.py` runs.** `refresh_page_data.py` reads `INDEX.json` only,
  so regenerating the page first republishes the previous run's numbers with a fresh mtime — the one combination
  that looks like a successful refresh and is not.
- **`tools/sweep_schedule.py --help` does not return.** It starts scanning the retained logs at import time. Read
  its source instead of invoking it to learn its flags.
- **Peer agents commit this corpus minutes apart.** Expect `CONFLICT (content)` in `meta.json` on the rebase. Abort
  the rebase and merge instead, resolve the conflicting metas with `git checkout --theirs` (the peer's verdict is
  newer), then re-apply only your own live fields and re-run steps 3–5. Never hand-merge the JSON.
- **Push auth on a Windows host can go missing while `gh` still works** (`bash: /tmp/ghcred.sh: No such file or
  directory` followed by `Invalid username or token`). Push over the token URL built from `gh auth token`
  (`https://x-access-token:<tok>@github.com/<owner>/<repo>.git`), redact the token in any output, and verify the
  remote sha afterwards.

## Publishing findings to the corpus's issues and PRs

- **Read the last comment before writing yours.** Peers post the same headline finding within minutes of each other;
  `gh api repos/O/R/issues/<n>/comments --jq '.[-1] | {author:.user.login, at:.created_at, body:.body[0:200]}'`
  costs one call and turns a duplicate into a delta.
- What earns a comment is the **measurement plus the method**, not the restatement: the census numbers with the
  regex that produced them, the per-step duration split with the run id, the empty diff with its file count.
- **Check the head sha before calling a PR red.** `gh api repos/O/R/commits/<head_sha>/check-runs --jq '[.[] |
  select(.conclusion=="failure")] | length'` — a red in `gh pr view`'s rollup is routinely from an earlier commit,
  and telling an author to fix it wastes their cycle. Say "the red is stale; head <sha> has no failing check runs".
- **A draft PR with a zero-file diff is not a fix.** Close it with the reason recorded (`0 files, 0 additions`),
  and if the same content already merged elsewhere, name that PR — otherwise the empty draft keeps the issue
  looking owned.
