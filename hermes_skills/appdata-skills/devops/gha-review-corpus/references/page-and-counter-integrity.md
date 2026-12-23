# Page and counter integrity: what not to re-derive

Two ways this corpus wastes a cycle: publishing a "drift" that only exists in a cached copy of the page, and
adding a second counter for a fact the tree already measures.

## Read the live page, never an extracted copy of it

Any text handed to you *about* the page — an attached-context extract, a summariser's rendering, yesterday's
transcript — can be older than the page and encodes numbers the page no longer shows. Fetch the HTML and parse it
before reporting a discrepancy:

```python
h = urllib.request.urlopen(urllib.request.Request(
        "https://eltonaguiar.github.io/GHACTIONS/", headers={"User-Agent": "Mozilla/5.0"}),
        timeout=90).read().decode("utf-8", "replace")
re.findall(r"GREEN_VERIFIED</td>\s*<td[^>]*>(\d+)", h)
```

Measured: an extract reported **442 workflows / 418 PROVISIONAL_GREEN**, while the live page and both committed
sources (`INDEX.json`, `data/workflows.json`) agreed on **457 / 402 GREEN_VERIFIED / 2 PROVISIONAL_GREEN**. Had the
extract been trusted, the finding would have been "the page disagrees with its own data" — a defect report about a
drift that did not exist. Quote the live figure with the fetch time, and reconcile it against `INDEX.json` before
any claim of page/data drift.

**A rendered cell can be truncated, and the clip is silent.** A compact inventory row showed
`orphaned_live=10` for a workflow whose `meta.json` actually read `orphaned_live=1065` — the summary row
clips long notes, so the number taken from it was a fragment of a sentence never seen. A comparison
built on it concluded the count had risen to 668 when it had roughly halved. Read the field from
`WORKFLOWS/<slug>/meta.json`, never from the rendered table, and never write a comparison when one of
the two figures came from a clipped cell: re-read both sources first. Correct the comparison in the
review document itself rather than quietly overwriting it — recording that a figure was misread is
what stops the same cell being trusted next cycle.

## A string present in the page is not a stale literal — locate it first

`"0 recorded" in html` returned `True` on a page whose ledger cell actually reads `reading ledger…` and fills from
`_state/validated-fixes.json` at runtime. The only occurrence was inside a code comment recording that the literal
had been *removed*. Substring presence is not staleness:

```python
for m in re.finditer("0 recorded", h):
    print(re.sub(r"\s+", " ", h[max(0, m.start()-260):m.end()+120]))
```

Before calling a number hand-typed or stale, check (a) it is body text rather than a comment/script string, and
(b) whether a JS reader overwrites that node at load. A cell that renders `reading ledger…` server-side and fills
client-side is correct behaviour, not a fallback that was forgotten.

A comment that documents a past correction is not body text, but it still misreads as a live figure when it is
phrased in the present tense ("measured, 433 documents exist"). Date it ("on the first measurement ... ") and point
at the data file instead of restating a count, or the next grep for stale numbers stops on it.

## Never mix baked and hand-typed numbers in one sentence

A row that derives most of its numbers and types the rest is harder to trust than one that types none, because the
derived numbers lend authority to the typed ones sitting beside them. Measured on the definitions table: of five
numbers in a single sentence, two were baked from `data/reviews.json` and three were typed by hand — and the typed
three (`433 documents exist, 404 cite a run id, 418 state a verdict`) had drifted to 436 / 418 / 432 while the baked
two stayed correct.

- Give **every** number in a row an id and bake it (`c-<section>-<field>`), then assert the whole sentence's shape in
  the `--check` pass — a partially-baked sentence passes any check that only knows about its baked ids.
- When adding ids, expect the baked-literal count to rise (81 → 84 here) and re-run `--self-test`; it proves a
  perturbed copy still fails, which is the only evidence the new ids are actually enforced.
- Do not "update" a hand-typed number as a one-off fix. The typed number is the defect; remove it.

## Do not add a counter for a fact the tree already measures

Before writing a new gate or tool, grep the existing tools for the same measurement — their docstrings usually
state the number you are about to "discover". `tools/count_reviews.py` already documents *"433 review documents,
404 cite a run id, 418 state a verdict, 3 contain a quoted log excerpt, 2 meet the rubric"* and says plainly that
*"the 402 GREEN_VERIFIED verdicts on the page rest on documents that, by the corpus's own standard, are not
evidence"*. A freshly drafted `check_verdict_evidence.py` measured the same gap from the same files and was
correctly deleted rather than shipped: two counters for one fact drift apart and the page then has to choose which
to trust.

```bash
grep -rln "quotes_log\|meets_rubric\|GREEN_VERIFIED" tools/ | head
```

If the gap is already published, the remaining work is a **decision** (reclassify the rows, or accept and label
them), not another measurement — say which decision is outstanding instead of adding a gate that will never be
turned on. Note that gating it loudly is a product call: a permanently failing check trains people to ignore red,
which is worse than a printed ratio.

## Same rule for verdict counts across two writers

A number that two documents both derive must be compared as a *claim*, not as a file timestamp: `INDEX.json` and
`data/workflows.json` can agree (457 rows, identical verdict counts) while a third rendering disagrees, and only
the pairwise reconciliation tells you which layer drifted. Compare counts per verdict label, then per slug; a total
match with a per-label mismatch is a relabelling bug, not a missing row.

## An evidence counter must be monotonic under additions

Counting one document per slug — the *newest by filename* — makes the corpus's measured evidence go **down** when
someone improves it: a stub named `__SUSPECT.md` or `REVIEW-LONGRUN-<date>.md` sorts after `REVIEW-EVIDENCE-<date>.md`
and displaces the document that carries the verdict. Measured: stubs added across 128 slugs moved
`states_verdict 312 → 304`, `quotes_log 44 → 43`, `meets_rubric 24 → 23`, and the `--check` guard reported it as
*"the corpus has FEWER items"* — i.e. as deleted evidence. Two rules follow:

- **Holdings are a union:** a slug *states a verdict* / *quotes a log line* if **any** of its review documents does.
  That is what "the corpus holds this evidence" means, and it cannot shrink when a document is added.
- **Rubric claims are not a union:** `meets_rubric` must still require a **single** document carrying verdict +
  run id + excerpt, because the rubric says *a verdict cites a run id and a log line*. Recomputing it as the AND of
  the three union flags lets three different files satisfy it — a weaker, different claim. Delete that recompute and
  keep the per-slug evaluation; do not keep the union booleans after it.

Ranking documents (best-of, verdict-first) also fails: preferring a verdict-bearing document over one that quotes a
log line drops `quotes_log` from 43 to 27, because the two properties live in different files. Union is the only
selection rule that is both monotonic and faithful.

## Descriptive statistics are not evidence

`median_bytes` / `max_bytes` describe the documents; they are not counts of what is held. A one-byte trim moved
`median_bytes 1125 → 1124` and failed the lost-evidence guard. Keep sizes in the printed comparison, but exclude them
from the shrink test — a guard that reds on a journaled size change trains people to `--write` past real losses.

## A stored snapshot is not evidence of main

`WORKFLOWS/<slug>/latest/workflow.yml` is a snapshot, and a stale one reads exactly like evidence. A stored copy
still described a deploy step as *"(sequential, per-target verified)"* while main had renamed it to *"(parallel,
per-target verified)"* and rewritten the body — a report built on the snapshot claimed the opposite of what had
happened. Before citing any stored copy run `tools/refresh_workflow_yaml.py --check` (it prints stale slugs;
`--write` refreshes copy + `meta.evidence`), and confirm the specific line against
`gh api repos/O/R/contents/<path>?ref=main`. Refreshing a stale snapshot also *arms* gates that were checking the old
text: expect a parity/size gate to fire on real drift the stale copy was hiding, and treat that firing as a finding
about main rather than a regression you caused.

## Gate chains: a rename orphans a baseline, the first failure hides the rest, and the failure may predate you

A validator is usually a chain of steps, and each mechanic below makes it look like it keeps finding new defects.

**A baseline keyed by a display name breaks when the name is edited.** The inline-block gate baselines oversized
blocks as `<slug>::<step name>` → `{lines, py_ish, why}`. A step renamed from `(sequential, per-target verified)` to
`(parallel, per-target verified)` and grown 815 → 868 lines left the entry keyed to the *old* name, so the same block
read as new and failed with "over the 250-line limit and not baselined". When a size/parity gate calls a
long-baselined block new immediately after a rename, re-key the entry and record the rename in `why`; do not
"extract the block" and do not delete the entry. `--write-baseline` regenerates the keys but rewrites hand-written
reasons — diff it and restore the prose.

**A failing step skips the rest of the chain.** Steps after the red one report `skipped`, not a verdict, so they can
be dead for as long as the first gate is red — and the figures they recorded keep ageing while the tree moves.
Budget N rounds when the chain is red, and after each fix confirm the *next* step actually ran (a `skipped` step
means you have fixed nothing yet, merely unmasked the next one). Fix them in order, one at a time: batching edits
across several red gates makes it impossible to attribute which change moved which number.

**Prove the failure is not yours before you "fix" it.** Evaluate the same tool against the parent commit in a
throwaway detached worktree:

```bash
git worktree add --detach <tmp> <your-commit>^
python <tmp>/tools/<the-gate>.py --check
git worktree remove --force <tmp>
```

If it fails there too, the gate was already broken and your commit only made it visible — say that, and report the
red as a pre-existing finding. Without this step the natural conclusion ("my commit broke the corpus") is wrong, and
so is the fix that follows from it.

When a gate hard-fails on "FEWER items", decide whether the shrink is real before reaching for `--write`: the tool's
own message says the same, and `--write` publishes the loss permanently, which is exactly the guard's purpose to
prevent.

## The trigger filter is part of the gate

A validator that runs `--check` on a file it does not trigger on is not validating anything. `index.html` was
absent from the validator's `paths:` list, so a commit changing only the page ran **no** checks at all — and the
step it skipped was "Page literals", whose entire job is comparing that page against `data/*.json`. Earlier page
commits had only "passed" because they also touched `tools/`, so the gate had been running for the wrong reason.

- When adding or auditing a gate, enumerate the artifacts it inspects and confirm each one is matched by its
  `paths:`. A filter written from memory silently validates the wrong set, and a green run then means nothing.
- Glob forms lie in both directions: `_state/**` matches nothing because the real path is
  `eltonaguiar/<repo>/_state/**`. Expand a candidate glob against `git ls-files` before trusting it.
- The same trap was still live for `WORKFLOWS/**`: every corpus WORKFLOWS dir is nested at
  `eltonaguiar/<repo>/WORKFLOWS/**`, so a commit changing only per-workflow `meta.json` or `reviews/` ran
  nothing — including the verdict-consistency and review-evidence gates that read exactly those files.
  Assume every corpus subdirectory is nested and prefix the glob; a root-level `WORKFLOWS/**` can stay as a
  fallback but is not the one doing the work.
- The cheapest test of a trigger is a commit touching only that artifact: if no run appears, the filter is wrong,
  not the change trivial.

## A counter that reads `git ls-files` cannot see an unstaged document

Reviews and artifacts measured from the tracked tree do not count a file that exists on disk but is unstaged. A
newly written review measured as invisible — `review_docs` and `meets_rubric` stayed flat — until it was staged.
Stage, measure, then commit the measurement together with the file; measuring first under-reports and reads like
the tool ignoring your work. The same measurement is the check that a new evidence document actually counts: a
rubric-meeting review should raise `meets_rubric` by one, and if it does not, the document is not being seen.

## A cost figure derived from a failure rate counts cancellations as failures

Usage-export `failure_pct` treats a run **cancelled** by a newer push the same as a failed one. On a repo taking a
commit every couple of minutes most of a busy workflow's "failures" are supersession, so
`failure_pct × minutes` is an upper bound on defect cost, not a measurement of it. Never turn it into an
attribution in prose ("workflow X is ~55% of the waste"): state the definition and the mechanism instead. The
same workflow can run clean on the day while the export still reports most of its history as failed.

## A verdict can outlive the evidence it cites

A row can keep the right verdict while the log line it cites has stopped occurring. A masked-failure entry quoted
`[ERROR] No training data available`, which appeared **zero** times in the two most recent runs — the failure had
changed shape into a skip that reads as success: `samples: 0` under a `threshold: 10`, then "not needed", then a
green job.

- Re-grep the cited string in the latest run before repeating a verdict. An absent citation makes the review stale
  even when the label is still right.
- Rewrite the review to the current mechanism with the new line quoted and the run id, rather than carrying a
  citation nobody can reproduce. A silent-skip mechanism is strictly harder to notice than a logged error, so it
  is the more valuable thing to record.
- Cross-check internal claims the same way: a run asserting "Last trained 0 days ago" beside `samples: 0` is
  claiming freshness it cannot have. Where two statements in one run contradict, that contradiction *is* the
  finding — and record which reading you could not distinguish rather than picking one.

### A report that cannot fail

An absolute count printed on a green run is a finding even when nothing is red. Three shapes seen in one
audit: `samples: 0` under `threshold: 10` then "retraining not needed"; `scanned=66 signals=0 saved=0` from a
scanner whose job is to emit signals; and `Orphaned live strategies: 668` logged at INFO before `exit 0`.
Each is a report, not a gate — the tool observes the anomaly and the job succeeds anyway.

- State the fix as a **bound plus an annotation**, not as another readout: either the count is bounded and
  enforced, or the step emits `::error`/`::warning` when it is exceeded. "It is printed" is not detection.
- **Corroborate across entry points before calling it systemic.** One zero is a quiet day; two independent
  workflows reporting zero the same day from different paths (a scanner at `signals=0` and a snapshot at
  `0 picks`) is what turns an observation into a verdict. Record both run ids.
- Keep the caveat that the count's meaning depends on its definition in the tool (`orphaned` is defined in the
  script, not in the log), so the number is evidence of a large unmatched population, not of N broken items.

## Landing a verdict correction: four artefacts, and never in the shared checkout

Editing `meta.json` + `latest/REVIEW.md` is half the job. The published surfaces are derived, and each is a
separate generator:

```
git worktree add -b review/<date> C:/Users/zerou/GHACTIONS-wt origin/main
python tools/build_index.py     --repo-dir <corpus>        # INDEX.json / INDEX.md
python tools/refresh_page_data.py --write                  # data/workflows.json (what index.html fetches)
python tools/bake_page_numbers.py --bake                   # hero/chip literals inside index.html
python tools/check_state_parity.py                         # INDEX vs page data
python tools/check_verdict_consistency.py                  # 0 new contradictions
python tools/refresh_page_data.py --check                  # byte-identical
python tools/bake_page_numbers.py --check                  # no drifted literal
```

**Do the edits in a throwaway worktree, not in `C:/Users/zerou/GHACTIONS`.** A peer seat commits there every
few minutes and keeps its own unpushed commits; `git pull --rebase` in that checkout conflicted on the peer's own
`DEDUP_APPROACH/…` doc and `WORKFLOW_DEEP_AUDIT.md`. From the worktree: commit, `git pull --rebase origin main`,
push `HEAD:main`, then `git worktree remove --force` + `git branch -D review/<date>`. The shared checkout ends
untouched and clean.

`bake_page_numbers.py --check` is the cheapest way to learn which published figures your change moved — it prints
the id and the `old->new` pair (e.g. `#c-chip-red '1'->'5'`, `#c-green-rubric '98'->'121'`). Bake rather than
hand-edit; a count on the page with no generator behind it is the drift the gate exists to catch.

### `git push` over HTTPS fails on this host even though `gh` is authenticated

`Invalid username or token ... Password authentication is not supported` while `gh api` works fine. The
`~/.gitconfig` helper is `!bash /tmp/ghcred.sh` and native git spawns a bash that cannot resolve that path (the
WSL `bash.exe` wins); `gh auth setup-git` also fails here because it shells out to Hermes' bundled git
(`Access is denied`). Two routes that do work:

- push with an explicit token URL — `git -c credential.helper= push "https://x-access-token:<token>@github.com/<o>/<r>.git" HEAD:main`
  (mask the URL when echoing; never print the token);
- for a source change, skip git entirely: `POST /git/blobs` -> `/git/trees` (with `base_tree`) -> `/git/commits` ->
  `/git/refs` -> `gh pr create`. That is how a one-file workflow fix was opened without a clone.

## Grep hits inside echoed script text are not output

A step whose `run:` is a heredoc or multi-line script is echoed into the log with ANSI colour codes, so a grep
for `FAILED`, `picks` or any variable name matches the *source* — `if 'FAILED' in str(s)`, `d.get('picks')` —
and reads exactly like the workflow reporting that value. Two discriminators:

- Strip the ANSI prefix and drop lines that begin like source (`if `, `elif `, `print(`, `import `, a bare
  assignment) before counting anything; the real output sits after `##[endgroup]` / a `=== ... ===` banner.
- **Annotations are the execution proof.** `gh api /repos/<o>/<r>/check-runs/<job_id>/annotations` returns an
  entry for every `::error`/`::warning` a step actually emitted. No annotations plus a success conclusion means
  the failure branch never ran — a stronger, cheaper fact than inferring it from the log body, and it settles
  whether a `::error`-guarded path executed at all.
