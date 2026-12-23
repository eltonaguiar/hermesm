# Corpus gate pitfalls (learned 2026-12-09)

Each gate in `validate-corpus.yml` can pass for the wrong reason. Check the gates actually
ran on the change you made, not just that the run is green.

## The run is green only if the gate ran

- `paths:` must include every artifact the gates read. `index.html` was missing, so a
  commit that changed only the page validated nothing — including *Page literals*, whose
  only job is comparing that page to `data/*.json`.
- Step order masks failures: when an early gate fails, later gates are skipped, and the
  next run reports only the first defect. Fix the first one and expect a second to appear.
- `on: push` with `cancel-in-progress` means a busy repo cancels most runs. Validate with
  `workflow_dispatch` (keyed per sha) when you need the result for a specific commit.

## count_reviews.py

- Reads `git ls-files`: an untracked review document is invisible. `git add` before measuring.
- Measures per slug across all `reviews/*.md` (union of flags), *not* the newest file. Older
  newest-wins logic made adding a stub (`__SUSPECT.md`, `REVIEW-LONGRUN-*.md`) sort last and
  REDUCE the count — reported as "the corpus has FEWER items", i.e. as lost evidence.
- `meets_rubric` still requires ONE document with verdict + run id + quoted excerpt. Do not
  recompute it as the AND of the three union flags; three files could satisfy that.
- Size keys (`median_bytes`, `max_bytes`) are excluded from the shrink check — a one-byte
  trim is not lost evidence.

## Testing an extracted `run:` block - use `bash -e`

Actions runs step scripts as `bash -e {0}` (errexit). Testing an extracted block with plain `bash` proves something
different from what CI does, and the difference is not cosmetic: a capture written as
`python gate.py > /tmp/out.log 2>&1; rc=$?` records `rc=1` under plain `bash`, then under `-e` the gate's normal FAIL
exit aborts the script **before `rc` is assigned** - the step goes red and the branch that reports the verdict never runs.

Capture a status that may be non-zero with `|| rc=$?`, never with a bare `; rc=$?`:

```bash
rc=0
python gate.py > /tmp/out.log 2>&1 || rc=$?
```

Always re-run the local test as `bash -e <script>`.

## Editing a `run:` block in a workflow YAML

Line-level splicing at an assumed indent corrupts the file. Block content indent is **not uniform across files** -
10 spaces in some, 8 in others - and a blank line directly after `run: |` makes a min-indent probe return 0, so
appended lines land at column 0 and terminate the scalar.

Reliable sequence:

1. `yaml.safe_load` the file and take `step["run"]` - already de-indented.
2. Build the new run text by appending to that string.
3. Measure the block indent from the raw file (min indent of non-blank lines under `run: |`).
4. Re-indent both the old and new strings at that width - **empty lines stay empty**, never `" " * indent` - and
   `str.replace(old_text, new_text)` the whole block in one shot, asserting `count == 1`.
5. Re-parse; only then write.

**Locate the block by scanning forward from the step's own `- name:` line**, not by searching backwards for a nearby
`run: |`. A fuzzy backward match picks a preceding step's block and re-indents the wrong region: the same edit that
worked on one file failed on the next with `mapping values are not allowed here` for exactly this reason.

Never insert a line at column 0 inside a block scalar: it terminates the scalar and the following lines parse as
YAML keys (`mapping values are not allowed here` / `could not find expected ':'`).

## bake_page_numbers.py

- Numbers in prose drift. A table row carried five numbers where two were baked and three
  were hand-typed (`433 documents … 404 cite a run id … 418 state a verdict` vs 436/418/432).
  Give every number an id and bake it; never update the typed one.
- `--self-test` proves the gate still fails on a perturbed copy. Run it after editing the
  literal map — a malformed patch can silently disable the tool.

## check_inline_blocks.py

- The baseline is keyed `<slug>::<step name>`. Renaming a step orphans its entry, so the same
  block reads as a brand-new oversized one. When a rename is legitimate, re-key by hand and
  record the reason; `--write-baseline` preserves the new key but rewrites the why.

## refresh_workflow_yaml.py

- Stored `WORKFLOWS/<slug>/latest/workflow.yml` is a SNAPSHOT. Reading it as current evidence
  produced a wrong report (claimed a step was still named "sequential" after main had been
  renamed to "parallel"). `--check` then `--write`, and re-check for `0 stale` before citing.

## Report prose is gated too

- **`check_report_slugs.py` rejects a hand-written enumeration of workflow names.** Every run of 3+ backticked names is
  checked against the real slugs, and a name that is not a slug fails the build: writing `live-monitor` where the slug
  is `live-monitor-refresh` is an error, as is naming a workflow by its display title. Use exact slugs, or point the
  reader at the tool (`--json`, Q7 findings) instead of transcribing a list. Do **not** add an allowlist entry to silence
  it — the allowlist is for job names and branch-only workflows, and a wrong slug is a wrong claim either way.
- A report is validated by the same gates as the data it describes: run the gate set against the file you just wrote,
  before committing, and expect it to catch prose as readily as JSON.

## Verdict hygiene

- A verdict's cited mechanism rots faster than the verdict. Two workflows were still
  `SILENT_FAILURE` for real reasons, but the quoted strings no longer existed in the logs
  (`[ERROR] No training data available`; `WARNING No strategy column` / `matched=0`).
- The current failure shapes were *reports that cannot fail*: `samples: 0` → "no retraining
  needed" → green, and `Orphaned live strategies: 668` → green. Re-read a recent log before
  trusting any stored note.
