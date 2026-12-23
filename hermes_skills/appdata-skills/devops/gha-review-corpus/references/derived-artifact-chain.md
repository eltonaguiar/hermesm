# Verdict corrections: the derived-artifact chain (meta.json -> INDEX -> page)

A verdict change is a THREE-file write. `WORKFLOWS/<slug>/meta.json` is the source of truth; `INDEX.json` /
`INDEX.md` are derived by `tools/build_index.py`; `data/workflows.json` (what the page renders) is derived
again by `tools/refresh_page_data.py` from INDEX. Editing the page file by hand, or editing a verdict
without rebuilding, leaves the corpus gate red: the validator fails first on
`check_verdict_consistency.py` ("page says GREEN_VERIFIED, INDEX says RED") and then, once those agree, on
`check_output_chain.py` ("<slug>: RED with no output_chain").

## Recipe

```bash
# 1. edit WORKFLOWS/<slug>/meta.json (json indent=1, sort_keys=True, ensure_ascii=False, trailing newline)
#    verdict, verdict_note, and for RED/SILENT_FAILURE/COST_DEFECT/MASKED: output_chain
python tools/build_index.py --repo-dir eltonaguiar/findtorontoevents_antigravity.ca
python tools/refresh_page_data.py --write
python tools/check_output_chain.py --check && python tools/check_verdict_consistency.py
python tools/validate_corpus.py            # json validity + conflict markers
git add -A && git commit && git push origin HEAD:main   # then confirm the Corpus validator run is green
# gh run list --repo eltonaguiar/GHACTIONS --workflow validate-corpus.yml --limit 3 \
#   --json databaseId,createdAt,conclusion,event,headSha
# gh run view <run-on-your-sha> --json conclusion,jobs --jq '.jobs[0].steps[] | select(.conclusion=="failure")'
```

`output_chain` requires four keys: `writes` (string naming the artefact/file/table), `on_main` (bool - does
the file exist on the default branch), `non_writer_readers` (int, counted from a real search of the repo,
excluding docs and the writer), and `state` in `{orphaned, empty-producer, uncommitted, dropped,
partial-api, none, unknown}`.

Verify each link before writing it:

- readers: prefer the EXACT path in a clone: `git grep -l '<exact/path>' origin/main -- '*.py' '*.php' '*.js'`
  then drop the writer file (basename search inflates: exact `genome/active_picks.json` = 12 files vs
  basename `active_picks.json` = 398). `gh search code "<exact/path>" --repo <owner>/<repo>` also works (a hit
  in `gha_logs/` or the writer's own workflow does not count)
- on_main: `gh api repos/<owner>/<repo>/contents/<path>`
- emission: the run log itself (`gh run view <id> --log | grep -iE 'exported|total trades|wrote|published'`)

Add extra `note` / `measured_by` fields with run ids and line numbers. The schema only requires the four
keys; the extras are what make the chain auditable later.

## Clearing the Output chain gate (the corpus validator's blocking step)

The `validate-corpus.yml` step that fails when the corpus validator is red is
`Output chain (every SILENT_FAILURE/RED/COST_DEFECT says where its output goes)` →
`python3 tools/check_output_chain.py --check`. Pass text:
`output chain recorded for all N SILENT_FAILURE/RED/COST_DEFECT/MASKED rows` (exit 0). Two other red-looking
things in that workflow are NOT blocking and must not be chased as if they were: the step
`Stored workflow YAML vs main (report only, daily)` is `if: github.event_name == 'schedule'` +
`continue-on-error: true` (it reports hundreds of stale stored YAMLs and still exits 0 overall), and
`refresh_workflow_yaml.py --check` returning exit 1 locally does not mean CI is red. Prove a failure is
pre-existing by comparing the failed-step list of your push run against the previous run on the parent commit
(`gh run view <id> --json jobs --jq '.jobs[0].steps[] | select(.conclusion=="failure")'`).

### Per-row measurement (do this against origin/main, not the stored snapshot)

1. **Read the LIVE workflow file**: `git show origin/main:.github/workflows/<file>` in the repo clone. The stored
   `WORKFLOWS/<slug>/latest/workflow.yml` can differ from main by a whole rewrite (it is refreshed only by a
   report-only job).
2. **Find the newest run** for that workflow: `gh run list --repo <owner>/<repo> --workflow <file>.yml --limit 3
   --json databaseId,createdAt,conclusion,event,headSha`. `meta.last_completed_run` is often older than live.
3. **Read the run log** and quote exact lines for the record: `gh run view <id> --log > run_<id>.log`. Whole-log
   scan with `grep -E 'ERROR|Exception|Traceback|failed|FAIL|Error'` and account for every hit (expected
   fallbacks are fine, e.g. geo-blocked exchange 451 then a fallback source serving the data).
4. **Check each output file on main**: `git cat-file -s origin/main:<path>` (exit 128 = not on main), then
   `git show origin/main:<path> | head` to see if it is empty/stale. Check `metadata` vs payload yourself — a
   file can claim `metadata.total_picks: 3` while `picks: []` because the validation step only asserts keys exist.
5. **Count non-writer readers with the EXACT path**, not the basename:
   `git grep -l '<exact/path/file.json>' origin/main -- '*.py' '*.php' '*.js'`, then drop the writer file. Basename
   grep inflates badly (measured: exact `genome/active_picks.json` = 12 files, basename `active_picks.json` = 398
   files because other projects and archives reuse the name). For a DB table, grep the table name and drop the
   writer script.

### State decision table (the vocabulary the gate accepts)

| Situation measured on main | state | on_main | note to write |
|---|---|---|---|
| Read-only check: no `git add`, `permissions: contents: read`, output is log + exit code | `none` | false | say the output is the log only, name what it reads |
| Output is DB rows written by a script (`INSERT IGNORE INTO <table>`) and no repo file is staged | `none` | false | name the table, the writer, row counts from the newest run |
| External API writes server-side state, no repo file | `none` | false | name endpoints and tables, cite status JSON |
| File exists on main but is stale and/or empty while producer logs N | `empty-producer` | true | file size, last update timestamp, what the log claimed vs what the file holds |
| File produced only on success; on failure the commit step is skipped (no `if: always()`) and the file is absent/stale on main | `uncommitted` | false | which file is absent and which is the old placeholder |
| File committed but 0 non-writer readers | `orphaned` | true | reader count 0 and how searched |
| Artifact only on the runner / GH artifact, never on main | `dropped` | false | artifact name and why it never lands |

Include `measured_utc`, `note` (newest run id + conclusion + verbatim log lines + on-main state + reader counts) and
`method` (the commands used). The gate only checks the four required keys, so the extras are what make the chain
auditable later.

### Pitfalls

- **A gate fix must not silently change verdicts.** If a row's newest run is already green, do NOT flip its verdict
  inside the `output_chain` commit: record the newest run and its log lines in `output_chain.note`, keep the
  recorded verdict, and leave re-adjudication to a review with its own `latest/REVIEW.md` and cited run id (a
  verdict change needs run + real side effect + whole-log scan). Flipping it here skips that evidence step.
- **`build_index.py` rebuilds EVERY row, so it publishes any peer's un-rebuilt `meta.json` edits.** Run it,
  then diff the verdict counts before/after and explain every extra slug change in the commit message. Measured:
  one `output_chain` commit changed GREEN_VERIFIED 371→372, PROVISIONAL_GREEN 1→5, RED 13→9, SILENT_FAILURE
  17→16 because an earlier commit had edited 4 metas without rebuilding INDEX. If you do not mention those, your
  commit looks like it mass-edited verdicts.
- **A depth-limited clone makes `git log -- <path>` useless.** After `git fetch origin main --depth=1` on the
  partial clone, every file appears to come from that one fetch commit. To get per-path history use
  `gh api 'repos/<owner>/<repo>/commits?path=<path>&per_page=3' --jq '.[] | [.sha[0:10], .commit.author.date, .commit.message[0:90]] | @tsv'`.
- **The corpus repo root has legacy `INDEX.json` / `INDEX.md` copies that are stale and unused by tools.** The
  live index is `eltonaguiar/<repo>/INDEX.json` (+ `INDEX.md`); the root-level pair can report a different
  verdict distribution (e.g. 377/1/16/10 vs the live 372/5/16/9) — do not "fix" the root copies as part of a
  verdict change unless a tool references them (`git grep -n INDEX.json -- tools/` shows none).

## Failure modes

- A workflow can commit its artefact and still be `empty-producer` (file written, `picks: []`, 0 trades).
- A workflow whose only output is a GitHub artifact is `on_main: false`, `non_writer_readers: 0`,
  `state: dropped`, no matter how many tables it computed.
- A `GREEN_VERIFIED` review sitting beside a log line reading "artifact ... missing - nothing to stage" is a
  wrong verdict, not a green workflow. Check the artefact, not the badge.
- Stored `WORKFLOWS/<slug>/latest/workflow.yml` drifts from live main independently of verdicts (measured
  2026-12-13: hierarchical-bayes 1,997 B stored vs 6,301 B live). Compare sha256 of stored vs live before
  reasoning from the stored YAML; `tools/refresh_workflow_yaml.py` owns that refresh.

## 2026-12-13 baseline facts (for scale)

Corpus validator was red on every schedule+push run from >=17:25Z because three rows
(db-sync-to-mirror, hierarchical-bayes, live_spike_trading) had page-verdict `GREEN_VERIFIED` against INDEX
`RED`/`RED`/`SILENT_FAILURE`. Rebuild commits `e8ac8c3` + `9bd0a7b` on GHACTIONS main turned it green (run
49157372811).
