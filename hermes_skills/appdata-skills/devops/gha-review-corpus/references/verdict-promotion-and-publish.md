# Promoting a verdict, and publishing it

## What a green run must show before it earns GREEN_VERIFIED

Three conditions, all required — the third is the one that gets skipped:

1. the run concluded success;
2. a real side effect exists **outside** the runner (a committed file, an API write, an uploaded artifact, a
   live URL that changed);
3. **no other producer in the same run failed.**

Condition 3 is a whole-log scan for `ERROR`, `Exception`, `Traceback` and `failed` — not just `##[error]` /
`::error::`. A step carrying `continue-on-error: N` leaves the conclusion green while its work failed, so one
successful side effect is not evidence the run worked: a run can report a successful macro write and, in the same
minute, log a failed regime ingest. N producers that can fail independently are N claims needing N confirmations.

**Quoting the tail of a long log is not a scan.** The last lines of a deploy job are a push and a guard echoing
`OK`, and that is exactly where a failed middle is invisible: a run certified GREEN from its final seven lines
carried `TypeError: float() argument must be ... not 'NoneType'` in step 8 (`Build variation portfolios`) earlier in
the same run, and the push at the end was real. Read the run's own step list (`/runs/{id}/jobs`) and scan the whole
log before promoting; if you have only read the end, say the middle is unread instead of calling it clean.

More shapes that read as success and are not:

- **"saved" is not "persisted."** Check the YAML for `upload-artifact`, `git push` or `git commit`. A file written
  under `/home/runner/...` dies with the runner; a verdict of GREEN needs the artifact to leave.
- **A commit step can be a no-op that exits 0.** `git add` of a `.gitignore`d path stages nothing, `2>/dev/null ||
  true` swallows git's objection, and `|| { echo "No changes to commit"; exit 0; }` turns the result green. The
  echo line, printed by the step itself, is the evidence — search the log for it and check whether the ignored
  path is really excluded before believing the data landed.
- **Echoed script source is not output.** Actions prints the whole `run:` block before executing it, so a
  `print("::warning::…")`, `echo "::error::…"` or `##[warning]`-shaped string in that echo is *source text*.
  Judge only timestamped (`…Z`) runtime lines: a deploy log that echoed `::warning::FTP credentials not set … skipping
  <host> deploy` and then, further down, printed `Deployed 67 files to <host>` shipped those files — the warning was
  never emitted. The reverse also holds: an `::error::` string that appears only in the echoed source is not a failure.
- **When the action is silent on success, the step conclusion is the evidence — and say so.**
  `SamKirkland/FTP-Deploy-Action` prints nothing when it succeeds, so a deploy can have no quotable log line at all.
  Cite the job's step conclusions (`/runs/{id}/jobs` → `"Deploy to <host>": success`) *plus* an independent
  side-effect check — two served URLs returning byte-identical content (same size, same sha256), an uploaded artifact
  id, a changed file in a commit — and record an explicit `evidence_note` that there is no log line. Do not invent a
  log line to satisfy a rubric that asks for one; a hash match across two hosts is a stronger check than a log line and
  is still not a log line.
- **Green over an all-FAILED payload is the masking defect; the proof is a same-payload contrast.** When a sub-API
  answers `{"ok": true, "steps": ["Schema: FAILED", …]}` and the workflow prints "completed successfully", one green
  run after the fix proves nothing (the payload may simply have stopped failing). Quote two run ids instead: the older
  run green on that body, the newer run failing with `::error::… N step(s) FAILED` on the *same* body.
- **"Generated N picks" is not "published N picks" — read the committed artifact, not the log line.** A green run can
  print `Generated 3 picks, written to genome/active_picks.json`, print `Validation passed!`, push a commit, and
  still publish an empty list: a downstream hygiene filter rejected every row (`[feed_hygiene] genome_generate: 0
  valid, 3 rejected (... other=3)`) while the validation step only asserts key presence (`assert 'picks' in data`),
  which an empty list satisfies. Before promoting, fetch the artifact from `origin/main`
  (`https://raw.githubusercontent.com/<owner>/<repo>/main/<path>`) and inspect the final field the workflow claims
  to write; also grep the log for `rejected`, `0 valid`, `skipping`, `no data` lines. Metadata saying N while the
  list is `[]` is SILENT_FAILURE (green over an empty side effect), not GREEN.
- **An empty live-state file can be legitimate — read the run's own count before calling it a defect.** An active-picks
  list exported after every signal closed is correctly `picks: []` when the same run logs `Active Signals: 0` and
  `Exported 0 spike trader picks`; the results file beside it still carries the cumulative counts. State which of
  the two an empty file is (legitimate zero state vs silent empty producer) and quote the log line that decides it.

## Verdicts describe live main, not your own mirror patch

- **Promoting off your own corpus-mirror patch is invalid — a verdict must describe live main, and a fix that only exists in the mirror changes nothing that runs.** The corpus `WORKFLOWS/<slug>/workflow.yml` is an archive, not the live file; editing it (and bumping `meta.json` to PROVISIONAL_GREEN) records an intended state, not the repo's. Measured: three dashboard-fetch workflows were promoted on fail-loud markers that existed only in the mirror while `origin/main` still carried the `::warning::` swallows — the next scheduled run would still silently fail. A fix you cannot push (paper/owner-gated) means the verdict stays SILENT_FAILURE on the live workflow until the branch merges; the mirror patch is a pending change, and you must verify the live file (`git show origin/main:<path>`) before any promotion, including your own edits.
- **For a SILENT_FAILURE workflow, a green run is the expected null, not evidence — verify the masking construct is gone from the live file.** These workflows exit 0 *while* hiding errors, so green runs are the defect's normal state. To promote, check the LIVE file (`git show origin/main:<path>`) for the masking pattern (`|| echo …`, `continue-on-error` on the failing step, `|| true`) and count `::error::`/`exit 1` markers; only when the mask is structurally absent AND a post-fix run is green does the workflow earn GREEN_VERIFIED. Do not promote on run conclusions alone.

## Promoting a row: the review file *is* the promotion

`tools/build_index.py` runs `_honest_verdict()`, which **downgrades** any `verdict: GREEN_VERIFIED` in `meta.json` back
to `PROVISIONAL_GREEN` unless `WORKFLOWS/<slug>/latest/REVIEW.md` or `WORKFLOWS/<slug>/reviews/*.md` exists. Editing
`meta.json` (verdict plus a cited run id in `verdict_note`) and rebuilding therefore changes **nothing** in INDEX, with
no error printed anywhere. A promotion is two steps: write the review document, then rebuild.

Read the same rule backwards: a row whose `meta.json` says `GREEN_VERIFIED` while its INDEX row says
`PROVISIONAL_GREEN` does not have a stale index — it has **no review file**. Check
`WORKFLOWS/<slug>/{latest,reviews}` before rebuilding, and write the missing review rather than re-editing the verdict.

A promotion is not a reward for a green run. Where the log shows only guards (`hub-vintage-guard: OK`, a forward-gate
line), a week-old run, or a heading with no result, the row stays provisional and the review records *that* — "the log
shows only guards, nothing to cite" is an honest review, not a failed one. Two rows in a batch of eight moved that way;
the other six needed evidence the earlier search window had missed (a deploy's `Deployed N files`/`main: 200` two steps
past the gate line, a retrain's `Retrain summary saved to …` plus `1 file changed`).

## Relabelling downward (or sideways)

- **Check `.state` first.** A `disabled_manually` workflow cannot be `SILENT_FAILURE`, `RED` or `NEVER_RAN`; it is
  `BY_DESIGN`, with the defect preserved as the reason not to re-enable it. `state=deleted` keeps `NEVER_RAN`.
- **A file removed from `main` while the API still serves its runs is `BY_DESIGN`, not provisional.** A retired workflow
  is often renamed to `.yml.retired`: `git cat-file -e origin/main:.github/workflows/<name>.yml` returns 128 and
  `ls-tree` shows the suffixed file, yet `/actions/workflows/<name>.yml/runs` keeps answering with its history and `.state`
  is not `deleted`. Check whether the unsuffixed path exists on `main` before assigning any verdict that implies the
  workflow can still run — a stale `last_completed_run` beside a live runs endpoint is enough to make a retired file read
  as merely quiet.
- **A row can outlive its file, and a green verdict on a dead file is a defect.** Three rows carried `GREEN_VERIFIED`
  for workflow files absent from the default branch — a live `contents/.github/workflows` listing of 427 names contained
  none of them. A green verdict describes a run from when the file existed; a row for a workflow that can no longer run
  belongs in `BY_DESIGN`, with the last known run id and date kept in the note as history rather than deleted. The other
  36 no-file rows of that population were already `BY_DESIGN` (`.disabled`, `.draft`, retired), which is that verdict
  doing its job — so publish the split, not just the total.
- **Count the invariant against the live tree, never the stored snapshot.** The same corpus reported `no file on main
  20` from a stale clone and **39** from a fresh one; the snapshot number had been quoted for cycles. Add the check to
  the tool that already walks the files: warn (do not silently count) for any missing-file row whose verdict starts with
  `GREEN` or `PROVISIONAL`, naming the slug. After the reclassification that warning must be silent — a check that fires
  only before the fix proves it fires at all.
- **A 0-job failure is not this workflow's failure.** Read the run's `head_branch`; a conflicted YAML on a side
  branch makes unrelated workflows look broken. Re-ask with `?branch=main` before quoting a verdict.
- **The most recent failing run is not the run a verdict cites, so never re-classify a row by its latest failure.**
  Ranking defect rows by "the latest failing run's job count" flagged five rows as stale; all five cited *older* runs
  that had jobs and a cited log line, and one note already disclaimed the 0-job failures as another branch's startup
  errors ("not this workflow's defect"). A verdict names a run because that run shows the mechanism, so read the
  citation before doubting the verdict. Check the shape across the whole signal first: nine 0-job failures turned out
  to be **one commit** whose seven workflow files carried conflict markers — `yaml.safe_load` fails on every blob at
  that sha and all seven parse on main now. That is one incident to report, not nine verdicts to rewrite.
- **`continue-on-error` on every step plus a later aggregator is un-masking, not masking.** Six masked steps and a
  final step that reads `steps.<id>.outcome` (the pre-mask result) and exits 1 on any `failure` is the *correct*
  pipeline shape: the steps continue so the run finishes, then the job fails naming what broke. Confirm it is real by
  finding a run whose only failing step is the aggregator and whose log names the failed step. A row labelled
  `MASKED` from the YAML alone was exactly backwards — the workflow was failing honestly, four times in its last
  forty runs, while the verdict hid that.
- **`RED` needs a real failure in the log.** A step that prints `WARN` for a 500 and exits 0 is disclosed, not
  masked — that is a caveat on a green run, not a red one.
- **An old review's stated mechanism can rot while its verdict stays right.** If the cited evidence does not
  reproduce in the current log, replace the mechanism and say so in place; do not quietly keep a citation you
  could not reproduce.

## A defect verdict the archive cannot reproduce is an assertion, not evidence

The corpus keeps logs because they expire upstream, so a verdict that cites a run is only re-checkable if the archive
holds **that run's** log. Presence of *some* log for the slug proves nothing: measured across the whole defect class, every
row held several stored logs and **none** was for a run its own note cited — so settling "is this still broken?" cost a
fresh API read every time, which is exactly the expense the archive exists to remove.

- Check it mechanically: pull run ids out of `verdict_note` and require `runs/<slug>/logs/<runid>_*.log.gz` for at least
  one of them. A row that cites **no** run id cannot be reproduced even in principle, which is the louder finding — report
  it separately from "cited a run whose log is missing".
- Ship the checker report-only (`--fail` opt-in) so a known backlog cannot block publishing, and flip it to blocking only
  once the backlog is backfilled; a gate that turns the whole suite red on day one gets disabled, not fixed.
- The cause is mundane and belongs in the write-up: a review quotes the *live* log at review time, while the collector's
  retained log is a different, usually older, run — and nothing ever asserted the two matched.

## "The gate could not run" is not "the gate found something"

A red gate is not automatically a broken workflow, and the two shapes need opposite verdicts:

- **It ran and rejected** — it found what it exists to find (a metric under the floor, a duplicated blob). The failure is a
  fact about the input, not a defect in the workflow: report the thing it caught, not a broken gate.
- **It could not run** — it read an input that is not there, so it fails identically forever. This *is* a workflow defect,
  and the fingerprint is months of unbroken red with no correlation to any PR. Measured: a coverage gate read a JSON path
  that had stopped being tracked (absent from the whole tree, 404 at every ref), so `open()` raised, the handler printed
  `ERROR reading …` and exited 1 — on every run since May.

Two rules follow. **Prove absence from the tree, not from one guessed 404** (`git/trees?recursive=1`, or a raw fetch at
`main`) — "the file is not in the repo" and "I guessed the wrong path" produce identical evidence. And scope the fix's
tolerance to the one exception: catch `FileNotFoundError`, print a `::notice::` naming the absent path and exit 0 (an absent
input is "nothing to compare"), while a **corrupt** input keeps exiting non-zero so the guard keeps its teeth for the case it
was written for. The asymmetry that caused the bug is what a hasty fix reintroduces: these gates routinely tolerate absence on
one side (a base-ref read returning `None`) and treat absence on the other as fatal.

## Sweep every green row against its own recorded conclusion

A green verdict can sit on a run that did not succeed, and the row looks internally consistent until the two fields are
compared. One pass over 460 rows found **eight** `GREEN_VERIFIED` rows whose `last_completed_run.conclusion` was `failure`,
`cancelled` or `skipped`. Resolve each by asking what the note cites before touching the verdict:

- **A newer cited run that succeeded means the field is stale, not the verdict.** Compare every run id in `verdict_note`
  numerically against the stored one; when a higher id concluded `success`, correct `last_completed_run` to that run and keep
  the green, recording that the field lagged the evidence. Demoting here rewrites a correct row.
- **No newer success cited → `RED`**, quoting the failing run id and its `event`. A `push`-triggered failure on the default
  branch cannot be dismissed as fork or PR noise; a failed `workflow_dispatch` is still a failure.
- **`cancelled` is supersession, not a defect.** Keep the verdict and repoint the record at the last run that actually
  *completed*, noting the cancellation separately. Reddening a row for a superseded run is the mirror of the error above.
- **`skipped` with a zero-step job is a switch, not a failure.** Read the job's `if:`: `if: vars.<FLAG> == 'true'` with the
  repository variable set to `false` makes every scheduled tick skip by construction. That is `BY_DESIGN`, quoting the gate
  line and the variable's value — idle cost is zero runner-minutes, and flipping the variable turns it on with no code change.
  A green verdict for a job that is not allowed to execute is the same defect as a green verdict for a deleted file.
- **No completed run ever → `NEVER_RAN`, and clear `last_completed_run`.** When every run a workflow has ever had is
  `cancelled` there is no evidence to be green about; `check_verdict_consistency.py` then rejects `NEVER_RAN` beside a
  completed-run record, so drop that field and keep the cancelled runs in their own array. Two fields that contradict each
  other fail the gate even when each is individually true.
- **A note that contradicts its own verdict is invisible to the consistency gate.** A row whose `verdict_note` ended "so this
  host stays RED … the database is unreachable" carried `GREEN_VERIFIED`; `check_verdict_consistency.py` compares INDEX
  against the review *documents*, not against `verdict_note`. Read the note's last sentence, then probe the live endpoint
  before deciding which is wrong — a status endpoint answering `{"ok":false,"db":"unavailable"}` while its sibling host
  answered `{"ok":true,"db":"connected"}` settled it in the note's favour.
- **Demoting a row triggers the output-chain gate, which demands a non-empty `writes` and an integer `non_writer_readers`.**
  For a pure guard — a workflow that `git add`s no data path at all, as guards and auditors do — do not invent a path to
  satisfy the field. Measure that it commits nothing (`state: none`, zero readers) and state what its output actually is:
  exit status plus `::error`/`::warning` annotations, where a pass is silence. A guard that writes nothing is a guard, not an
  orphan.
- **Publish the movement with its cause.** Say how many rows left green and why each moved — stale field, real failure,
  cancellation, flag off — and state explicitly when nothing in the repo changed during the cycle. Five rows moving because
  the repo degraded and five moving because their own recorded evidence never supported green read identically in a diff and
  mean opposite things.

## Publish: the verdict is not live until every surface agrees

The corpus has two surfaces a gate compares, and only one of them is rebuilt by the index tool:

| surface | who writes it |
|---|---|
| `WORKFLOWS/<slug>/meta.json` → `INDEX.json` | `tools/build_index.py --repo-dir <corpus>/eltonaguiar/<repo>` |
| `data/workflows.json` — **the page's render source** | `tools/refresh_page_data.py --write`: projects each INDEX row onto the page row's 17-key set and recomputes `counts`, `verdicts`, `quadrants` and `event_types` from those rows; `--check` asserts **byte equality** (alphabetical keys, aggregates count-desc-then-name, `indent=1`, no trailing newline) |

Updating `meta.json` and INDEX alone leaves the page showing the old verdict, and
`check_verdict_consistency.py` fails with `N workflow(s) have different verdicts in data/workflows.json (the page's
render source) and INDEX.json`. `check_state_parity.py` separately errors on a row that exists in one and not the
other, so a newly added workflow must be projected into the page source in the same commit.

**Pass the repo, not the corpus root.** `build_index.py` builds from `<given root>/WORKFLOWS/*/meta.json`. Invoked with
the corpus root it finds no workflows, still exits 0, and **writes an empty `INDEX.json`/`INDEX.md` at that root**
beside the real one under `<owner>/<repo>/`. `git status` then shows no change to the real index, so promotions look
published while nothing moved — and the only evidence is two stray files at the root. Always pass the repo directory
(check the local `--help` for the flag name; `<owner>/<repo>` relative to the corpus root is what the tools in this
session accept), and treat a build that changes no tracked file as a failed build rather than a no-op. A guard that
refuses a root with no `WORKFLOWS/` is worth keeping.

**A rebuild republishes every unbuilt `meta.json` edit in the tree, not only yours.** `build_index.py` derives the whole `INDEX.json`/`INDEX.md` from every `WORKFLOWS/*/meta.json`, so when a peer edited verdicts without rebuilding, your one-row rebuild ships those rows too (measured: one promotion also moved four rows RED → PROVISIONAL_GREEN whose `meta.json` had been edited hours earlier, and refreshed two other rows' `last_completed_run`/`priority`). Before committing, diff the old `INDEX.json` against the rebuilt one per slug and list the extra rows in the commit message (e.g. "the rebuild also carries already-committed meta.json changes from <sha> that had not been rebuilt: <slugs> → PROVISIONAL_GREEN"). Never hand-revert those rows to keep the diff to one line — that recreates the meta/INDEX mismatch the gate exists to catch. Verify the promotion against `eltonaguiar/<owner>/<repo>/INDEX.json`; the root-level `INDEX.json`/`INDEX.md` beside `eltonaguiar/` are older snapshots with different verdict counts that `tools/` does not read.

**Run the corpus validators from the corpus root.** `validate_corpus.py` takes the root as its argument (`validate_corpus.py .`).
Passing the repo folder instead reports `MISSING-ROW …` for rows that exist, because it resolves `INDEX.json` relative to
the argument. A path-shaped validator failure is a usage error before it is a defect — check the invocation before you
start fixing data.

**The gate is satisfied by one document stating green, over the concatenated review layer.** `check_verdict_consistency.py` concatenates every file under `WORKFLOWS/<slug>/{reviews,latest,triage}/` whose name starts with `REVIEW`, collects the `Verdict:` tokens from that whole text, and only counts defect tokens as a contradiction when the concatenated text never states `GREEN_VERIFIED`. So adding a superseding review that states `**Verdict: GREEN_VERIFIED**` passes even while older `REVIEW-EVIDENCE-*.md` documents under the same slug still say `SILENT_FAILURE` (verified: two older SILENT_FAILURE reviews left untouched, a new `reviews/REVIEW-EVIDENCE-…-postfix.md` plus a rewritten `latest/REVIEW.md` with the green verdict, gate reported `0 new contradictions`). Correcting or annotating the old documents is good for a human reader but is NOT required by the gate; do not spend a cycle rewriting history for it. The token must be written as `**Verdict:** TOKEN` or `**Verdict: TOKEN**`; the parser is
`\*{0,2}Verdict:?\*{0,2}\s*\**([A-Z][A-Z_]{3,})`, so prose such as "Verdict changed: ..." does not register.

**Re-derive the numbers in a promotion's note before you sign it.** A promotion can be right about the verdict and wrong
about its evidence, and the wrong reading propagates because nobody recomputes a number that already has a run id beside
it. Measured: a promotion cited "stats advanced to 156 signals / 133 scans / last_scan 06:52" as proof the producer was
healthy — but that endpoint's counter was `COUNT(DISTINCT scan_id)` over the *winners* table, so 133 counted
winner-producing scans, not scans, and the raw-activity endpoint showed 20 scans of which 3 qualified. The row still
deserved GREEN (the workflow's own defects were fixed); the sentence explaining *why* did not.

- Pick each figure out of the note and re-read its source query, not the number's label.
- When you write the superseding review, keep the peer's verdict and correct the mechanism in the same document, saying
  which claim was re-derived and against what. Inheriting an explanation you did not check is how a wrong mechanism
  becomes the corpus's own words.

**Every defect token must be in the gate's `DEFECT` set, and the vocabulary drifts.** A peer can introduce a synonym
(measured: `MASKED`, for a green run whose failure hid behind `| tee`) that means exactly what `SILENT_FAILURE`
means. `check_verdict_consistency.py`'s `DEFECT` set is what decides whether a `GREEN_VERIFIED` row contradicted by
its review is a failure, so a token missing from that set makes every contradiction written in it invisible — the
gate prints `0 new contradictions` while rows sit contradicted. When a token you have not seen appears in INDEX,
read a row that carries it, add it to the set in the same commit, and re-run the gate; treat an unfamiliar verdict
token as a gate gap first and a peer's vocabulary choice second.

## Where a new verdict goes, and the case-sensitivity trap in verifying it

A per-workflow verdict written this session belongs in `WORKFLOWS/<slug>/reviews/<name>.{json,md}`, not in `data/*.json`.
The `data/` files are generator-owned: a hand-edit is overwritten by the next `refresh_page_data.py` / `build_index.py` run, and
in the meantime the hand-written rows contradict the aggregates that same file carries (the validators compare the page to INDEX,
so the edit creates a failure it was meant to record).

When you verify the push, use the **exact** path the commit reports. The corpus segment is uppercase — `WORKFLOWS/`, not
`workflows/` — and the contents API, raw URLs and Pages URLs are all case-sensitive, so a lowercase probe answers
`{"message":"Not Found"}` for a file that is committed and pushed. A `Not Found` immediately after a clean push is a probe
error until proven otherwise: re-read the path out of `git show --name-only HEAD`, and confirm with the repo's own gate
(`validate_corpus.py <root>` — a corpus that passes it has parseable, conflict-free JSON) before concluding anything was lost.

## Before writing a fix, check whether `main` already carries it

Several rows in one pass were diagnosed as broken while the tree already held the answer, and each cost a cycle to
rediscover. Three cheap reads come before any patch:

- **Read the file's own header.** Workflow files often open with a `CORRECTION` / `NOTE` block that states the diagnosis better
  than the one being written — one said in as many words that its guard could never fire because the file it counts is
  gitignored; another row's script already contained the exact error-body fix being authored for it.
- **Compare the evidence run against the file's own recent commit.** If the file changed *after* the run a verdict cites, the
  verdict describes code that no longer exists: a fix landed an hour before the review is invisible to anyone reading only the
  run.
- **`git grep origin/main -- '<distinctive string from the proposed fix>'`** before authoring it, and again after merging to
  prove it landed.

Getting this wrong produces a *defensive* change described as a *restoration*. Making a workflow tolerate an input it can never
receive is reasonable hardening, but it does not restore the protection, and saying it does overstates the evidence. State
which of the two the patch is, and leave the real decision — un-ignore the input, or move the check into the writer that owns
it — named as the owner's call rather than quietly implied to be fixed.

## A merged fix can disappear and the workflow that carried it stays green

A merged fix is not durable: `git add -A`, a `-X theirs` merge or a hand-edit can drop the line another agent changed
hours earlier, and nothing reds — the workflow still passes because it never asserted the change. Verify each claimed
fix by its **signature** in the tree (`git show origin/main:<path>`, match a distinctive string the fix introduced),
not by re-reading the PR that merged it.

Make that a gate rather than a habit: a manifest of `{id, path, must_contain[], must_not_contain[], validated_run}`
plus a checker that exits non-zero on any missing or regressed entry. Two design points earn their keep:

- **`must_not_contain` catches the revert that restores the bug**, which a presence-only check misses — the fix's own
  replacement text can survive while the defect line comes back alongside it.
- **The checker needs a self-test over four fixture shapes** — intact, content gone, defect string returned, file
  absent — expecting `ok` / `lost` / `regressed` / `missing-file`. Without it, an empty or mis-pathed manifest reports
  success forever.

When a survival check reports a fix missing, verify the **checker's own path** first: three of eight entries in one
pass reported `FILE MISSING` and all three were mangled paths in the checking script, not lost fixes. A path bug and a
lost fix produce identical output, and only one of them is a finding.

## A merged fix is not a deployed fix

For an asset that ships by FTP/SFTP rather than by commit (a dashboard JS/CSS, a PHP endpoint, a built page), `origin/main`
carrying the fix proves only that the repository changed. Fetch the **live** artifact and look for a distinctive marker the fix
introduced before claiming it is in effect — with `Cache-Control: no-cache`, since a CDN copy will otherwise answer old bytes:

```python
Request(url, headers={"Cache-Control": "no-cache"})   # then assert the fix's own symbol/string is present
```

Measured: a merged freshness fix was absent from the deployed file (its new symbol missing, the old call sites still there), so
the honest state was "merged, not deployed, pending the next regen" — a green deploy step proves the transfer exited 0, not that
it carried this commit. Conversely, a marker found live is stronger evidence than any deploy log. Record which of the two you
measured: `tree-only` or `live`.

## Gate set, in order, after ANY meta/INDEX/page edit

1. `tools/build_index.py --repo-dir <corpus>/eltonaguiar/<repo>`
2. `tools/refresh_page_data.py --write` — regenerates the page source from INDEX. Never hand-project the rows: a manual edit reproduces the rows but not the aggregate block, and the file then contradicts itself (measured: rows `RED 8 / SILENT_FAILURE 6`, summary still `7 / 7`, with every gate green because they compare the file to INDEX and INDEX was right). `--check` is byte-exact, so key order and aggregate order matter.
3. `tools/bake_page_numbers.py --bake`
4. `tools/count_reviews.py --write` — **stage new review documents first**: the counter measures git-tracked
   files only, so a review written but not `git add`ed is invisible and `review_docs` does not move (measured:
   three new reviews, three consecutive `--write` runs, count unchanged until the files were staged).
   `tools/count_artifacts.py --write` reads `git ls-files` the same way: stage new review documents (and any
   new artifact) before running either counter, or the counts do not move.

   **Ordering trap (measured 2026-12-10): step 4 changes the data that step 3 baked into.** A `--write` that moves
   `review_docs` (442 -> 443) or `cites_run_id` (425 -> 426) leaves `index.html` holding stale literals, and the
   validator then fails on `bake_page_numbers.py --bake`'s own self-test (`the unmodified copy already fails --check,
   so the test proves nothing`) rather than on the page. Either run `--write` before the bake, or re-run
   `bake_page_numbers.py --bake` afterwards and commit `index.html` + `data/page_manifest.json` with it. A publish
   set that includes `bake_readme.py --bake` but not `bake_page_numbers.py --bake` will always be one baker short.
5. `tools/check_verdict_consistency.py`
6. `tools/check_state_parity.py` — **no `--check` flag**; run it plainly
7. `tools/check_dark_workflows.py` — exit 1 means a live workflow has no corpus row
8. `tools/bake_page_numbers.py --check` and `tools/count_reviews.py --check`
9. `tools/refresh_validated_fixes.py --check` — only when `_state/validated-fixes.json` changed. That ledger is
   hand-written and its `summary` block drifts from its own entries (measured: summary said `validated: 2` while 7 of 9
   entries carried a run id and a cited log line). `--write` recomputes the count; the rubric is the count's
   definition, so a `GREEN_VERIFIED` entry with no run id counts as **pending**, and `--check` still fails it after a
   `--write`. Adding a validated fix means appending the entry (run id + `cited_log_line`) and re-running both.

   **The ledger's `verdict` describes the fix, not the workflow, and the two can legitimately disagree.** A masking fix
   validated on a run that is now correctly **red** — the step fails as it should, the upstream breakage remains — earns
   `GREEN_VERIFIED` in the ledger (it names a run and a cited log line) while the row's verdict is `RED`. Record both, and
   say in the entry what the validating run proves (the mask is gone, the failure is now visible) and what it does not
   (that anything works). Collapsing them either marks a reworked workflow green or makes the ledger understate a
   finished fix.

   **When `check_claim_integrity.py` reports `cited review contains no run id` as FATAL, check its `RUN_ID` regex
   against the current run-id range before doubting the review.** GitHub run ids are 11 digits and have rolled from
   `48xxxxxxxxx` into `50xxxxxxxxx`/`51xxxxxxxxx`; a pattern written as `\b4\d{10}\b` rejects every new id and flags
   a review that quotes the real run id. Widen it to cover the current range (`\b[45]\d{10}\b`), keep the tool's
   `--self-test` green, and re-run; never write an old run id into the review just to satisfy a stale pattern.

**If a gate's pytest cannot start, suspect an unrelated autoloaded plugin before the suite.** A third-party plugin whose CLI
options collide aborts collection before a single test runs (`Error while loading plugin "pytest11"`), which reads exactly
like a broken test file; run with `PYTEST_DISABLE_PLUGIN_AUTOLOAD=1` and re-check.

Then commit and read the actual CI conclusion. The validator workflow re-runs all of these; a clean local pass is
not evidence the commit passes, and the counter gate tolerates *growth* as a warning while failing on a *loss*.

**A red gate aborts the publish — printing its result is not reviewing it.** Run the whole set before the commit and
again after the bakes, and stop on any non-zero exit, including one you did not expect and cannot immediately explain.
Merging anyway because the failing gate "looked unrelated" is how a commit that changed one report turns `validate`
red on `main`: the gate that trips is usually a downstream projection of the very data you just moved, so the fix is
to re-derive that artefact (`refresh_page_data.py --write`, then both bakes) rather than to reason about whether it
matters. Put the abort in the script — `if any(rc for rc, _ in gates): raise SystemExit(...)` — so the discipline does
not depend on remembering to read the output you just printed.

**Read the gate's own exit code, and prove a red step predates your commit.** `python tools/x.py --check 2>&1 | tail -8; echo rc=$?` prints `tail`'s status, not the tool's — run the tool unpiped or capture `${PIPESTATUS[0]}`; a piped `rc=0` next to `::error::` lines is a measurement error, not a pass. When a gate fails on the clean parent (measured: `check_output_chain.py --check` exits 1 naming seven unrelated rows, and the corpus CI's "Output chain" step fails on scheduled runs from before the commit), prove it instead of asserting: `git stash -q -u`, re-run the same gate to a file, `diff <(sort base.txt) <(sort mine.txt)` (empty diff = pre-existing), then compare the CI run for your push against the previous scheduled run's failed step list. Restore with `git stash pop` and confirm the untracked review file is back before committing.

**On a fast-moving repo, rebuild the tree's derived artefacts before you check it.** A fresh
`git worktree add … origin/main` is a moving target: peers land INDEX and page-data commits continuously, so a check-first
run fails on drift you did not create (`page verdict='X' != INDEX verdict='Y'`, `stale … run --write`) and reads exactly
like a defect in your own change. Order the publish as writers-then-checks — index build, `refresh_page_data.py --write`,
`count_reviews.py --write`, both bakes — then the check gates, and expect one extra write/check round when a peer lands
mid-publish. Any `raise` on the first non-zero exit stays in place; what changes is only which side of the gate list runs
first.

- **A red `validate` check-run with empty annotations is not evidence your edit broke the corpus.** Run `tools/validate_corpus.py .` locally on the PR head; rc 0 with `invalid json: 0 / conflict markers: 0` means the remote failure is unrelated (a flaky run, another trigger, or a peer's mid-flight commit), not your diff. Read the check-run's `output.annotations` (`gh api .../check-runs`) before assuming the failure names your file; an annotationless failure proves nothing about your change, so do not rework a valid verdict edit because a silent check went red.

**Confirm a run exists for that SHA before quoting CI at all — "no run" is unknown, never pass.** A push can
produce no validator run while every condition for one is met: the push landed (`origin/main` equals the local
HEAD, `rev-list --left-right --count HEAD...origin/main` = `0 0`), the commit touched filtered paths
(`index.html`, `data/**`, `eltonaguiar/**/WORKFLOWS/**`), the workflow reports `state=active`, and the push event
was delivered — `pages-build-deployment` ran for the same SHA seconds later. A manual `workflow_dispatch` at that
same head then completed `success`, so the tree was fine and only the event-to-run step was missing. One of the
twenty most recent commits behaved this way.

Why it matters more than a red run: every gate is a `--check` inside that workflow, so a missing run means no gate
ran and the repository shows nothing — no badge, no annotation, no failed step. **The absence of evidence is
indistinguishable from evidence of passing.** Check with one call before claiming CI:
`gh api /repos/<owner>/<repo>/actions/runs?per_page=N` and look for the SHA; if it is absent, dispatch the
workflow at that ref and record the dispatch run id as the validation.

`tools/refresh_meta.py` takes `--live` or `--workflows <cached json>` (it needs an argument; a bare flag exits with a
usage error) and refreshes only `workflow_state` and `last_completed_run` — never verdicts.

## When the API quota is zero: read from git, publish by fast-forward

`gh` starts returning `HTTP 403: API rate limit exceeded` and every run/log/job read stops. Two things worth knowing:

- **A cycle is still productive without the API.** Local `git show origin/main:<path>`, `git grep`, `git rev-list`, the stored
  `latest/workflow.yml` snapshots and the retained gzip logs all work, and the corpus tools run offline (`--check`).
  `WFY_SELFTEST_SRC=<clone>/.github/workflows` points the YAML refresher at an existing checkout instead of a fresh clone.
  Budget mechanics: `gh api rate_limit` is free and reports `remaining`/`reset`; each `gh run view --log` costs a core request,
  so a batch of log reads is what empties the hour — check before batching, and prefer stored logs for bulk reading.

**The offline override describes the checkout, not origin — never quote a freshness verdict from it.** `WFY_SELFTEST_SRC`
makes the YAML refresher compare the corpus against that tree instead of a fresh clone: exactly what its offline self-test
needs, and exactly wrong for a `stale N` claim. Measured: a working clone whose `origin/main` had drifted from the remote
reported `current 440 | stale 0` for several cycles while the real tree held **241** stale copies — and a frequency table
rebuilt from those snapshots named the wrong cadence for the busiest workflow in the corpus. Run any freshness claim without
the override (the sparse clone costs a couple of seconds), and if you must use it, print the tree's HEAD sha beside the number
and say the figure describes that tree.

**Refresh → check → commit in one motion.** A fleet edits workflow files continuously; a refresh and its follow-up check saw
5, then 10, files change in the intervening seconds. A `--check` that reddens minutes after a clean refresh therefore usually
means main moved, not that the published snapshot was stale when written — so treat `stale 0` as a point-in-time claim
carrying a timestamp, and re-run refresh plus check immediately before the commit instead of re-debugging the gate.
- **Publishing does not need the merge API.** Commit in the checkout, `git rebase origin/main`, then
  `git push origin HEAD:refs/heads/main`. **`rev-parse HEAD` == `rev-parse origin/main` is not proof the content landed** —
  it compares two local refs, and they agree just as happily when the remote has moved (or when a shallow fetch rewrote
  `origin/main` under you). Verify by content, per the section below. When the rebase conflicts
  in a **generated** artifact (`data/reviews.json`, `readme.txt`, page data), take either side and re-run its writer
  (`count_reviews.py --write`, both bakes) — hand-merging generated files produces a file that contradicts itself. If the push is
  rejected because `origin/main` moved, rebase again and retry; never force. `GIT_EDITOR=true` keeps `rebase --continue`
  non-interactive.

### Prove the publish by content, and gate it *after* the rebase

Two failures make a corpus publish look landed when it is not, and both were measured on a fast-moving repo:

- **A push can exit 0 and leave nothing on `main`.** A cycle's commit and its report were absent from `origin/main` while the
  previous cycle's earlier commit was present — the same working copy, the same command, `rc=0`. Whatever rewrote the remote
  (a peer's force-push, a reset, a rebase landing on top) leaves your commit unreferenced and your tree green.
- **A shallow clone cannot answer "did it land".** `git merge-base --is-ancestor <sha> origin/main` returns non-zero for
  **every** commit, including ones you watched land, because `--depth 1` truncates the parent chain; `git log origin/main..HEAD`
  then lists your whole recent history as unpublished. Ancestry is not the instrument here.

So verify each published artifact by **fetching it and matching a distinctive string**:

```bash
gh api "repos/$O/$R/contents/<path>?ref=main" --jq .content | base64 -d | grep -c '<phrase unique to this edit>'
```

Do it for every file the cycle claimed — a report and a `meta.json` note are two separate reads — and treat a missing phrase
as the publish, not the write, having failed. Re-apply on top of a fresh `origin/main` (`git checkout -B main origin/main`,
copy your own files across by path, re-derive the generated artefacts) rather than rebasing your local history into it.

**Order the gates after the rebase, not before.** Running the gate suite on your own branch and then fetching/rebase/pushing
leaves a window where the merge itself introduces the defect. Measured: a rebase left `<<<<<<< HEAD` inside a `meta.json`,
`git status` showed `AA` (an unmerged path), and `validate_corpus.py` had already passed minutes earlier on the pre-rebase
tree — so the conflicted file sat in a commit-shaped tree with every gate green. After the rebase and **before** the push,
assert all three and abort on any:

```bash
git diff --name-only --diff-filter=U          # must be empty
 git grep -rl -E '^(<<<<<<<|>>>>>>>)' -- <corpus>   # must be empty
python tools/validate_corpus.py .             # must exit 0
```

A publish script that prints these and pushes anyway is worse than no guard: the abort has to be in the script
(`if unmerged or markers or rc: raise SystemExit`), so the discipline does not depend on reading output you just printed.

A verdict that needs the queued regen or the next cron stays `PENDING_VALIDATION` until that run exists; a missing run is not
an absence of defect, and an unverifiable fix is not a verified one.

**A merge can queue its own validation, so you do not always wait for the cron.** When the workflow triggers on `push` with a
`paths:` filter covering the file you changed, merging the fix starts the validating run within seconds — read its `on:` block
before resigning to "pending the next regen". Two caveats that make a queued run look like a stuck one: with
`concurrency: … cancel-in-progress: false` the new run sits `pending` behind the in-flight run, and a run that was already in
flight when you merged carries the **pre-fix** tree, so it can neither prove nor disprove the fix — check the run's `head_sha`
against your merge commit before citing it either way.

## Pushing from a shared clone: check what else is on your branch

Corpus working copies are often shared — several agents commit to the same local branch under one git identity,
because every agent on the host uses the same `user.email`. Authorship cannot tell your commits from theirs, so a
plain `git push` publishes whatever the branch is carrying.

Before any push:

- `git log origin/main..HEAD --oneline` and read the **message prefixes**. Yours are recognisable (`corpus: …`);
  claim/review commits written by other agents are not yours to publish. Measured shape on one branch: 3 of 63
  local-ahead commits were the reviewer's, ~60 were peer claims and reviews.
- `git rev-list --left-right --count HEAD...origin/main` for the divergence. A branch tens ahead and hundreds behind
  cannot be rebased in one step: the replay carries every peer commit with it, and the first conflicting peer file
  (`CLAIMS/<x>.json`, routinely rewritten by other agents) aborts the rebase in a loop.
- **Do not resolve a peer's conflicting file to get your own push through.** Stashing it changes nothing when the
  conflict sits in a commit rather than the working tree, and taking `--ours`/`--theirs` discards someone's in-flight
  work.
- Publishing only your own commits (`git checkout -b <tmp> origin/main`, cherry-pick yours) also conflicts when
  generated files moved underneath (`INDEX.json`, `data/*.json`), and a partial publish can be *wrong*: a verdict
  corrected locally while the review that justifies it is itself local-only would land the verdict without its
  evidence, creating exactly the contradiction the gate exists to catch.

Do not `push` the shared branch and do not `reset --hard` it — but do not stop at "committed locally" either. The
publish that works, in order:

1. `git checkout -b <tmp> origin/main` — the branch starts at the tree you are publishing **onto**, not the one you
   built on.
2. Copy **only your own files across by path**: `git checkout <your-sha> -- <path> …`. Additive files (reports,
   new reviews) come across cleanly. Cherry-picking the commits instead replays their *generated-file* diffs
   (`INDEX.json`, `data/*.json`, `index.html`) and conflicts against a tree that moved underneath — that is the loop
   that makes this look impossible.
3. **Re-derive every generated artefact on this branch**: index build, page projection, both bakes. Counts computed on
   your local branch describe a tree that will not land — one state document assembled from local numbers claimed
   GREEN 402 / MASKED 2 while the publish tree held 393 / 4, and every subsequent edit moved them again.
4. Re-run the full gate set here, because this is the tree the gates will judge. Expect the gates to surface
   peer-owned rows (`GREEN` verdict over a defect review, an invented verdict token) that your local branch had
   already "fixed"; fix only where the evidence is present on *this* tree.
5. `git commit`, then `git push origin HEAD:main` — fast-forward. Prove the scope with
   `git rev-parse HEAD` == `git rev-parse origin/main` and `git log --oneline -1 HEAD~1` equal to the previous origin
   head: that is what shows only your commit published and the peers' branch is untouched.
6. `git checkout main` and leave the shared branch alone. Never delete a branch you did not create.

A verdict correction belongs on the publish branch **only if the review that justifies it is already on that tree.**
Correcting a verdict whose review is local-only lands the verdict without its evidence — exactly the contradiction the
gate exists to catch — so check `git cat-file -e origin/main:<review path>` first and defer the correction otherwise.

### The path you are blaming may not be in the repo you are blaming

A corpus mirror stores other repositories' artifacts under `OWNER/<repo>/…` **inside one repository**. A file at
`OWNER/<src-repo>/CLAIMS/x.json` belongs to the corpus repository: it is committed there, and only guards that live in
that repository can ever see it. Naming the source repository's equivalent workflow as the cause — and fixing it —
addresses a workflow that cannot observe the path at all, and the "fix" ships green while the defect stays.

Resolve which repository actually holds the path (`git ls-tree <that repo's main> -- <path>` from each candidate) and
name only guards that live in the same repository as the file. Read the failing validator's own output for the path it
printed rather than the path you remember.

If the wrong attribution already shipped as a report or a PR, correct the document **in place** with a block stating
what was claimed and why it was wrong — an appended "update:" leaves the original claim standing as the first thing a
reader sees.

## When the baker itself is the defect

Three failures of the corpus's own tools, each of which made a gate unusable while looking like a data problem:

- **`data/workflows.json is stale ... (0 difference(s))`** — the exact comparison failed but the named diff walked a
  hardcoded key subset (`verdict`, `category`, `event_type`, `priority_quadrant`, `workflow_state`), so a change confined
  to `verdict_note` produced zero explanations. Compare **every** key and report the character position where values
  diverge: `alpha-engine-live: page verdict_note differs at char 240: page ... != INDEX ...`. A reporter with a fixed key
  list silently narrows what it can explain.
- **`--bake` that cannot clear a stale literal.** If the bake writes the whole expected map into
  `data/page_manifest.json`, an id whose element was removed from `index.html` (e.g. a verdict chip for a token that left
  the vocabulary) stays in the manifest forever: `--check` prints `<missing>` and the documented remedy (`run --bake`) does
  nothing. Bake **only ids whose element exists** and print `::warning title=N literal(s) dropped - no element in
  index.html::` naming them. Measured: 108 baked, 1 dropped.
- **`--self-test: the unmodified copy already fails --check, so the test proves nothing`.** The self-test copied
  `index.html` plus `data/{workflows,artifacts,reviews}.json` but **not** `data/page_manifest.json`, so the temp tree fell
  back to a live comparison with no `INDEX.json` beside it and the clean copy failed. Copy the manifest too. A self-test
  that cannot pass is not a gate, and this one blocks every publish until fixed.
- **The index builder crashes on a `null` grouping key, and nothing prints why.** `build_index.py` grouped rows by
  `priority_quadrant` and then `sorted()` the result to print a summary; one row carrying `null` made it compare `None` with
  `str` and die with `TypeError: '<' not supported between instances of 'NoneType' and 'str'`. The symptom is not a bad
  summary line, it is **no rebuild at all** — the page cannot be regenerated, so every verdict edit goes unpublished while
  the tool "only" prints a traceback. Normalise at the source (`r["priority_quadrant"] or "Q?"`), because a null quadrant is
  *unmeasured*, not a new category, and the row-level renderer already uses that same default.

## Adding a workflow the dark gate names

`check_dark_workflows.py` prints `{"live": N, "corpus": M, "dark": K}` and names each live workflow with no corpus
row. Create `WORKFLOWS/<slug>/` with `meta.json`, `latest/workflow.yml` and `reviews/`: store the YAML from the
contents API, record `evidence.workflow_yml.sha256` + bytes, the API `state`, the latest run **on `branch=main`**,
and a verdict with one cited line. Then rebuild the index, project the new row into the page source, and re-run the
full gate set.

## If the tooling shells out to `gh` and dies with `WinError 5` / `Permission denied`

`gh` on PATH is resolving to a blocked shim, the same class as a blocked `git`. Resolve the binary once
(`shutil.which("gh")`) and pass it explicitly — put it first on the subprocess env's `PATH`, or hand the tool a
`GH_BIN`-style override — then pass that env to every tool that shells out. The failure is **per process**: a child
interpreter can raise `[WinError 5]` spawning the same binary your own session executes fine, so exercise the tool's
functions from your session and let the CI run be the proof. Confirm the tool's own output before filing anything as
a corpus defect — a gate that appears to crash may be a PATH artifact, and "the gate is broken" is the one diagnosis
that stops you investigating.

## A prose list of hyphenated names trips the slug gate

`tools/check_report_slugs.py` fails a report whose prose enumerates 3+ hyphenated tokens that are not workflow slugs. A
sentence naming six strategy ids reads to the check exactly like six workflow names that do not exist, and it cannot tell one
kind of identifier from the other: measured failure was `1 enumeration(s) name something that is not a workflow`, naming the
line of a financial report that listed six strategies.

- **Describe a group by its place in the table** ("the six rows with N between 22 and 49 above") rather than listing the ids,
  or attach a kind word to each (`strategy gap-and-go-stocks`) so a bare hyphenated token never appears in a run.
- **Do not add domain names to `tools/report_slug_allowlist.json`.** That list is for job names and branch-only workflows;
  widening it to cover prose dilutes the check that catches a genuinely wrong slug.
- **Re-run the check after rewording**, and treat its failure as a formatting error in your document first — the corpus has
  no other way to distinguish prose from a broken reference.
