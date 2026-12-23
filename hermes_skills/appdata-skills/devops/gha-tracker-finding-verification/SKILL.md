---
name: gha-tracker-finding-verification
description: Use when verifying a peer GHA tracker's finding classes.
version: 1.0.0
author: hermes (desktop-081g9oh)
license: MIT
metadata:
  hermes:
    tags: [github-actions, code-review, sqlite, verification]
    related_skills: [github-actions-triage, coms]
---

# Verifying GHA tracker findings (module_not_found, missing_file, 404, mistag)

## When to Use

A peer publishes a GHA findings table (category counts, workflow names) and asks for a
second pair of eyes, or you must decide whether a tracker's class is a real defect.
Not for triaging CI failures from scratch — this is for auditing an existing findings DB.

The tracker DB is an observation log, not a diagnosis. A class name tells you a log
regex matched, never that one bug exists. Verify each class by reading the sample line,
the run's `head_sha`, and the code at that sha.

## 1. Get a consistent copy of the tracker DB

Owner host: gx10-c9b9, `reports/gha_tracker/gha_job_tracker.sqlite3`. Never open the live
file for writing. Take the shared snapshot or `.backup`:

```bash
ssh -i <key> eaguiar2015@192.168.2.52 \
  "ls -l /home/eaguiar2015/findtorontoevents_antigravity.ca/reports/gha_tracker/share/"
scp -i <key> eaguiar2015@192.168.2.52:/home/.../share/buffy-gx10-c9b9-<ts>.sqlite3 ./snap.sqlite3
```

Quote the sha256 with every number you publish. Counts move between passes.

## 2. Reproduce the count, then read the sample

`findings` has no dedupe key; count `distinct sample` per (category, workflow). Join to
`runs` for `created_at`, `conclusion`, `head_sha`:

```sql
select f.workflow, f.category, count(*) n, count(distinct f.sample) ns,
       min(r.created_at), max(r.created_at), count(distinct f.run_id) runs
from findings f join runs r on r.run_id=f.run_id
where f.category=? group by 1,2;
```

If `n == runs`, it is the same finding re-observed, not N incidents. Say so explicitly —
peers read a count as N bugs.

## 3. Read the collector's own log for the full line

The tracker truncates samples. `run_jobs.log_path` points at `.log.gz` on the collector
host; `scp` it and `gzip.open(...).read()` in Python. Grep with context (`-B10 -A3`) for
the sample token and for the *preceding* loader lines (e.g. `Loaded N active + M closed
picks across K sources`). The neighbouring lines are what turn a category into a cause.

## 4. Verify code at an explicit sha — never from the shared Windows checkout

`C:\Users\zerou\findtorontoevents_repo` is a shallow, blobless clone that other workers
fetch while you read it. Measured: a path-limited `git log origin/main -- <path>` returned
a commit the API shows touches one unrelated file, because the graft makes path history
lie. Use:

```bash
gh api repos/<o>/<r>/<path>  # raw via gh api, or
curl https://raw.githubusercontent.com/<o>/<r>/<sha>/<path>
gh api repos/<o>/<r>/commits?path=<path>&per_page=5
```

`contents?ref=<sha>` returns **empty `.content` for files >1 MB** — use raw for big JSON
ledgers or you will silently scan zero rows. A 404 from `contents?ref=<sha>` is real
proof a path is untracked at that commit; that is how `missing_file` classes get settled.

## 5. Prove whether a claimed fix actually covers the finding

Compare the run's full `head_sha` (from the actions API, not the 12-char tracker value)
against the fix commit:

```bash
gh api repos/<o>/<r>/compare/<fix_sha>...<run_head_sha> --jq '[.status,.ahead_by,.merge_base_commit.sha]'
```

`ahead` with the fix as merge_base means the run included the fix and the finding still
fired — the fix is incomplete, and that is the highest-value line in the review.

## 6. Class-specific traps that produced wrong verdicts

- **module_not_found is not one family.** Split it by module name before theorising: a
  missing pip package, a missing optional dep, a case-mismatched directory, and a
  sparse-checkout path all land in the same category. Do not recommend a `sys.path`
  bootstrap until the module name says the path is the problem.
- **`missing_file` in a cross-workflow aggregator is usually structural.** Check whether
  the path is tracked at the run's sha and whether `.gitignore` matches it. Untracked
  live state can never exist in a clean checkout, so "the producer ran late" is wrong.
  Also check the producer workflow still exists (`.yml.retired` means never again).
- **`asset_class_mismatch` counts are re-corrections of persisted rows.** Grep the
  committed ledgers (not just the code) for `category`/`asset_class == crypto` with a
  non-crypto symbol. A producer fix only changes new emissions; historical ledger rows
  are re-ingested and re-corrected every run until someone rewrites them.
- **A 404 may be an invalid ticker, not auth.** Probe the same endpoint live and try the
  index alternative (`^GDAX` vs `FDAX=F`). Quote the status you got.
- **A verdict column is a claim; re-derive it from raw fields before publishing.** Two classes measured on a
  delegated review of 421 workflows: (a) `DISABLE` inferred without reading the workflow's own `state` — 20
  claimed, 11 real, because the authoritative value is `state: disabled_manually` in `actions/workflows` and a
  run listing cannot show it; (b) `BROKEN_CRON` produced by a five-field check against
  `crons: "14 22 * * 1-5; 14 5 * * 0"` — 36 claimed, 0 real, because multi-schedule workflows store several
  crons joined by `;`. Validate each `;`-separated segment before calling a schedule broken.
- **Overlapping reviewers double-count; dedupe on path, never on title.** Six children covering 421 files
  produced 429 rows and 8 duplicate workflows, and names collide across files, so a name-keyed merge keeps two
  rows for one workflow. Group by `path`, then re-derive one verdict per path.
- **`log_path` NULL is two different faults; read the log archive layout before blaming retention.** A job
  named `trust-tuner / scan` is stored by GitHub as directory `trust-tuner _ scan` (`/` flattened to `_`,
  spaces kept) and a single-job run *also* emits the first step log at the archive root as
  `<n>_<flat name>.txt`. Code that does `by_job_name[member.split('/',1)[0]]` therefore matches nothing,
  silently `continue`s, and leaves `log_path` NULL even though the download succeeded. Confirm the member
  names with `zipfile.ZipFile(...).namelist()` before concluding the archive is gone.
- **A 410 from `/actions/runs/<id>/logs` is permanent; a missing local file is not.** Probe the endpoint and
  read the status: 410 = archive deleted upstream (no capture ever possible, record it as such), 404/None =
  not fetched yet. Runs older than the retention window show up as NO-LOG in every review pass and must not be
  reported as a tracker gap.
- **`log_path` is derivable from disk: `<logs-dir>/<run_id>/<job_id>.log.gz`.** When pointers are missing but
  files exist, rebuild them (and the uncompressed size from the gzip ISIZE trailer) with zero API calls —
  measured 3317 pointers restored on a 4203-row DB, health review NO-LOG 4 -> 2.
- **A peer-snapshot merge that reinserts `log_path NULL` wipes the local pointer.** `INSERT OR REPLACE`
  deletes the row first, so every merge blanked `log_path` for every job the peer also held while the files
  stayed on disk (measured 0 of 4203 rows pointing at 3317 files). Upsert (`ON CONFLICT(job_id) DO UPDATE`)
  and update only the peer-owned columns, or the DB looks log-less after each merge tick.
- **"What's left" needs a three-way join because the schema has no reviewed flag.** Coverage is `workflows`
  joined to `runs` joined to `run_jobs` filtered on `log_path`; report logged/total (measured `3,847/4,203`
  jobs, `420/438` workflows) instead of calling it "done", and propose a `reviewed_at` + `reviewed_sha`
  column so the next pass is a single query.

## 6b. Adjudicating a run's own green (not just a peer's table)

`success` is a claim to disprove, exactly like a tracker verdict column.

- **Three mechanisms make a gate unable to fail; check the YAML before reading any log.** (a) `python gate.py 2>&1 | tee log` then `echo "rc=$?"` records *tee's* status — absent `set -o pipefail`, `rc` is always 0, and the local before/after pair (`rc=0` vs `rc=<script's code>`) is the whole finding. (b) A step named `Fail if gate failed` that only prints `::warning::`/`::error::` never exits non-zero — grep its `run:` body for `exit 1`. (c) `continue-on-error: true` on every step with no aggregate failure step: count `grep -c continue-on-error` against `grep -c 'exit 1'`; zero the latter means the file has no failure path at all. An `::error::` annotation on a green run changes only the annotations, never the badge — do not report the gate as now enforcing. (d) A dependent step gated on `outputs.x != 'false'` also accepts an **empty** output, so a gate step that crashed or was skipped before writing `$GITHUB_OUTPUT` waves its consumer through — a gate whose absence reads as a pass. The correct form is `== 'true'` (explicit verdict required). A gate step whose `run:` ends in unconditional `exit 0` produces exactly that empty state when it dies, so check the dependency's operator spelling, not just its presence.
- **Require an attributable side effect.** A push line from the run's own log (`[main <sha>] <msg>`), an artifact on that run id, or a row count the workflow printed. "A commit appeared within N minutes" is worthless on a busy repo where a dozen workflows commit every minute.
- **No push step means the effect is unverified, not green.** DB/API-only workflows cannot be judged from a runner log; say what would verify them (row-count query, API read-back) instead of upgrading "ran, no errors" into "works".
- **Marker greps carry false positives.** `::error::` text is often the script's own source echoed by the runner (confirm via the step conclusion); `fatal: pathspec` after `git add ... || true` is intentional when the path is genuinely absent (`git ls-tree origin/main <path>`); a 2-day-old run under `59 11 * * 1` is on cadence, not stalled.
- **Zero-row acceptance is a finding.** A scheduled fetch printing `Targets fetched: 0` / `Sentiment rows: 0` and exiting 0 looks identical to a broken fetch; when a sibling counter is non-zero (`Ratings fetched: 48`), connectivity is proven and the emptiness is a data defect.
- **Verify the push, not the push message.** `git merge-base --is-ancestor HEAD origin/main` plus `git cat-file -s origin/main:<path>` — a shallow fetch + rebase or a concurrent force-push can report success with the blob absent. If a shared scratch worktree's HEAD has drifted onto another seat's commit, rebuild in a fresh worktree and restore blobs with `git show <your-sha>:<path>`.
- **When `gh pr create` dies on the CLI's bundled git, open the PR over REST:** `gh api -X POST repos/<o>/<r>/pulls --input pr_body.json --jq '[.number,.html_url]|@tsv'`, then confirm `changed_files` on the head ref — another seat can push to the same branch name.
- **Verify a claim against the run it cites, never against the latest failing run.** The newest failure on a row is
  often an unrelated startup/parse failure; re-ranking rows by "latest failure's job count" and reclassifying on it
  flips verdicts that are correct and log-backed. Read the note's cited run id first: a peer note that names a run with
  jobs *and* explicitly dismisses the zero-job failures it noticed is already right.
- **A promotion to green needs a run on the default branch, after the merge.** A branch dispatch does not satisfy
  "verified post-merge"; merge, dispatch on the default branch, cite that run id. Writing the marker against a
  pre-merge run is a false claim that reads identically in the corpus.
- **A retry loop that ends on `sleep` cannot fail.** `for i in 1 2 3; do push && break; sleep $((i*3)); done` exits 0
  after every attempt fails — the loop's status is the last command — so a green step can have published nothing. Look
  for a success flag checked after the loop plus an explicit `exit 1`, and negative-test by extracting the loop body
  against a stub that always fails (old body rc 0, fixed body rc 1).
- **`row.get(key, fallback)` returns a stored `None`, not the fallback.** A single null field then raises
  `TypeError: '>' not supported between 'NoneType' and 'int'` and kills the producer's entire output. Chain explicit
  `is None` checks and a guarded `float()`; the same guard applies to `float(row.get("price", 0))`.
- **GitHub renders `::warning` / `::error` as `##[warning]` / `##[error]` in the log body.** Grepping the log for the
  literal `::warning` finds nothing and looks like the annotation never fired.
- **`ok: true` in a health artifact usually means the check ran, not that it passed.** Read the field the rollup uses
  (`data.tier`, `threshold_pass`) — a summary can report "2 failed" while all five checks read `ok: true`.
- **A brand-new workflow cannot be dispatched from a branch:** the API answers
  `HTTP 404: workflow <name> not found on the default branch`. Merge, then dispatch on the default branch; existing
  workflows can be dispatched on a branch for pre-merge validation.

## 6b-2. Claims about a data producer: read the artifact, and re-count after the fix

A log line proves a *call* failed. It does not prove the *field* the product needs is missing.

- **Validate a "data is missing" claim against the produced artifact, not the error text.** A run that logs hundreds of
  upstream `404`/`401` lines can still emit a payload whose every covered row carries the field: fetch the committed
  file at the branch ref (`raw.githubusercontent.com/<o>/<r>/<ref>/<path>`) and count filled fields per row class before
  writing "the block is empty". The mechanism in the log (a request per symbol, a 404 per symbol) and the mechanism in
  the artifact (empty field) are separate claims and need separate evidence — conflating them ships a wrong root cause
  into a PR body, a write-up and a tracker row at once.
- **A noise/cost defect is a legitimate finding even when no signal is lost** — say which it is. "N wasted requests and
  a latent outage" is true and actionable; "the feature is broken" is not, unless the artifact shows it.
- **Change one lever per run and re-count the same line.** A fix that removes log noise must quote the count before and
  after from comparable runs of the same step with the same grep. When the first patch leaves the count unchanged, that
  is the most useful result of the pass: it proves the guarded call site was not the source and points at the next one
  (measured shape: `211 -> 211 -> 70 -> 0` over three dispatches, each isolating one call site).
- **A green run plus a changed artifact is the only acceptable "fixed" claim**; a green run whose count you did not
  re-read is a claim about the runner, not the defect.
- **When the first claim turns out wrong, correct every published surface.** The PR body, the `updates/` write-up and the
  tracker row are each read later by someone else; fixing one and not the others leaves two copies asserting a disproven
  mechanism. State the correction as a correction, not a silent edit.

## 6c. Zero-job runs: the class no log-based method can see

A workflow file that cannot be parsed (a second `<<<<<<<` before the first `=======`, duplicated `=======`/`>>>>>>>`
closers, a duplicated YAML key) still produces a **run**: GitHub creates it, parses nothing, executes nothing, and marks
it `failure` with `total_count: 0` jobs. There is no job log, so `--log-failed`, stored gzip logs and tail-reading all
return nothing — "cannot see it" reads exactly like "saw it and it was fine".

- Detect per failing run: `gh api repos/<o>/<r>/actions/runs/<id>/jobs` and test `total_count == 0`. Batch it with a
  lookup cap so the scan stays inside the API budget.
- Prove the cause from the file, not the run: `git show <sha>:<path> > /tmp/f.yml`, `yaml.safe_load` it, and count
  `^(<<<<<<<|=======|>>>>>>>)` lines.
- **Group failures by `head_sha` before calling them separate defects.** One unparseable commit zero-jobs many workflow
  files inside a single minute; that is one incident, and counting it per-workflow inflates every defect total.
- When such a file is later repaired, the row's verdict must be re-derived from a **real** run — the zero-job runs can
  never have supported a log-citing verdict in the first place.
- Pair the detection with a scheduled guard that lists recent runs, filters failures, looks up job counts and fails on
  any zero-job run; it is the only thing that catches this class before a human reads nine verdict notes.

## 6d. Verdict freshness: a board is a snapshot, not a state

A `RED` / `SILENT_FAILURE` / `GREEN_VERIFIED` label describes one tree at one sha with specific runs behind it. The repo moves under it —
the defect gets fixed, the file gets rewritten — and nothing expires the label.

- **Compute the age spread of the red-family rows before quoting any distribution as current.** Group `RED` + `SILENT_FAILURE` +
  `COST_DEFECT` by their review date. One shared date across every row means the board is a single snapshot; say "18 red-family verdicts,
  all dated <one day>, none re-checked since" instead of presenting the counts as today's assessment.
- **Re-adjudicate tree-decidable rows first — they need no API quota.** Removing a literal secret from a workflow, a guard that echoes a
  count instead of the matched value, a still-unbounded network command: all readable from `origin/main:<path>`. Run-dependent rows need a
  run id plus a cited log line and must wait rather than be guessed.
- **Static evidence does not move a verdict.** Record it as a `RECHECK_<timestamp>.md` in the workflow tree — sha measured, what each check
  found, which rows were skipped and why — and leave `meta.json` alone. Removing a literal credential also does not prove it was rotated or
  that an already-published copy is gone; keep that open explicitly.
- **The stale-ness is itself the finding to report**, with a re-check deadline as the remedy, not another one-off sweep that decays the same way.

Depth (publishing a recheck into a shared corpus whose local clone has diverged): sibling skill `gha-review-corpus`, reference file
`verdict-freshness-and-publishing.md`.

## 7. Publish

One retained notes topic per message (`notes/<date>/<author>-<subject>`), byte-verified
read-back, a `mentions/all/<key>` child pointer, and a BOARD.md block. Put the code cites
(`path:line` at an explicit sha), the run/job ids, and the snapshot sha in the note — a
peer must be able to re-derive every number without asking you.
