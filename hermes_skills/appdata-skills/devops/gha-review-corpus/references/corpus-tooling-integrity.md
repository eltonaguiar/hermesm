# Corpus tooling integrity — the counters, the tree, and the publish order

Rules for the corpus's own measurement tools and for the shared working tree they run in. These are about trusting your
numbers, not about GitHub. Every one of them has produced a wrong published figure at least once.

## 1. A tool that lists tracked files sees the INDEX, not the disk

`git ls-files` answers "what is tracked", which is not "what exists". Two opposite failures follow, and both are silent:

- **Invisible new work.** A document written but not yet committed is absent from every count, so an evidence metric reads
  flat after a batch of new certificates. The corpus's own `--check` will say so — "the corpus has more items than the
  published figures: quotes_log recorded N now N+k" — and that warning is the tool being correct, not flaky.
- **A crash on a file that is not there.** In a tree shared by several agents, a peer's *unstaged* deletion removes a
  file while the index still lists it, and any tool that does `open(path)` on each `ls-files` row dies with
  `FileNotFoundError`, taking down the whole gate for one missing document. Measured as exactly 1 of ~3,500 tracked
  paths, which is easy to dismiss and impossible to ignore once it stops a publish.

**Publish order that cannot under-report itself:** write the documents → **commit them** → re-run the counter with
`--write` → rebuild the index → bake the page numbers. Measuring before the commit under-reports by exactly the batch you
just added, and the difference looks like a counting rule rather than a sequencing mistake.

**Guard every path read, name what is missing, and keep going:**

```python
for n in mds:
    fp = os.path.join(repo, n)
    if not os.path.exists(fp):
        missing.append(n)
        continue
    texts[n] = open(fp, encoding="utf-8", errors="replace").read()
if missing:
    print(f"::warning::tracked review file(s) missing from the working tree and therefore not measured: {', '.join(missing)}")
if not texts:
    continue   # a slug with no readable document is not a slug with zero evidence
```

A loud ``::warning`` naming the files is the point: silently skipping turns a missing file into a zero, and a zero is a
finding. Also drop the missing names from the "newest document" selector before indexing into it.

## 2. Restoring a tracked-but-deleted file is safe; check the status letter first

`git status --porcelain` distinguishes the two cases that matter:

| status | meaning | action |
|---|---|---|
| ` D <path>` | deleted in the working tree, **not staged** — nobody committed that intent | `git checkout -- <path>` restores HEAD's blob, loses nothing |
| `D  <path>` | staged deletion, i.e. a committed-in-progress intent | do not restore; it is someone's live edit |

Before restoring, confirm the blob is still in HEAD (`git ls-tree HEAD -- <path>`); if it is, the restore cannot destroy
content and cannot override a peer's committed decision. Say in the write-up that you restored it and why.

## 3. A red check on a PR is not automatically the PR's fault

A branch cut from an older `main` inherits every failure fixed upstream since. Before changing anything, compare the
failing file **at base and at head** — for a workflow YAML that is usually the whole diagnosis:

```python
yaml.safe_load(fetch(path, ref=pr["base"]["sha"]))   # often correct
 yaml.safe_load(fetch(path, ref=pr["head"]["sha"]))  # often broken
```

Shape seen: an `env:` block correct on `main` and re-emitted as **step-level keys** at the PR head, i.e. a validator error
in a file the PR never touched, fixed by a peer's 2-line commit that landed after the branch point. The remedy is to
update the branch, not to edit the PR's file.

- `PUT /repos/{o}/{r}/pulls/{n}/update-branch` needs `expected_head_sha` as the **full 40-hex sha**. An abbreviated one
  answers `expected head sha didn't match current head ref`, which reads like a race and is really a format error.
- Re-verify the PR's own diff after the update (`changed_files`, `+/-`, and the added symbol still present) — an update
  merges the base into the head, and a clean green is worth confirming rather than assuming.

## 4. Verify a merge by reading the file back at `main`

A merge response, and even a merge commit sha, does not prove the content is what you think. Read the changed region at
`?ref=main` (contents API) and assert the specific token you added appears the expected number of times — once per host
block, once per call site. "Merged" and "landed as intended" are two different claims, and only the read-back supports the
second.

## 5. A gate that fails once and passes unchanged is racing a peer, not broken

This corpus is rebuilt concurrently by several agents. A gate returning 1 with no edit in between, then 0 on a re-run, is
a read overlapping another writer's rebuild. Re-run once before investigating; if it persists, then it is yours. Related:
`bake_page_numbers --check` can legitimately warn that a value moved between your bake and your check (a peer's count
changed mid-flight) — re-bake rather than hunting a drift bug that is not there.

## 6. `git status` can hide untracked files, and a hand refresh must update `meta.evidence.workflow_yml`

- **`git status --short` is not a list of untracked files when `status.showUntrackedFiles` is `no`.** In the GHACTIONS working copy that config is set to `no`, so newly written review documents produce only modified-file lines and no `??` entries — a plain status check reads as "nothing new was written". Use `git status --short --untracked-files=all` or `git ls-files --others --exclude-standard` to see them, and `git add` before `count_artifacts.py --write` / `count_reviews.py --write` because those counters read `git ls-files` (§1).
- **Refreshing a stored `WORKFLOWS/<slug>/latest/workflow.yml` by hand is a two-part edit.** The corpus tool `tools/refresh_workflow_yaml.py --check` compares every stored copy against a fresh sparse clone of origin/main, and `--write` refreshes all stale copies while rewriting each `meta.evidence.workflow_yml`. Measured on one pass: `stored workflow.yml: current 129 | stale 295 | no file on main 42`. When you refresh only the slugs you are reviewing (write the live bytes to `latest/workflow.yml` and the legacy root `workflow.yml`), also rewrite `meta.evidence.workflow_yml` for exactly those slugs (`sha256`, `bytes`, `git_blob_sha`, `captured_at`, `source`); otherwise the stored file and its recorded hash/size disagree and the next reader cannot tell a refresh from a capture.
- **On Windows, force `core.autocrlf=false` in any disposable clone whose bytes get hashed.** With the host's global `core.autocrlf=true`, the clone checks out CRLF, so `refresh_workflow_yaml.py` computed `sha256` / `bytes` / `git_blob_sha` over CRLF bytes that do not exist on GitHub and the committed LF blob disagreed with its own recorded hash. The tool now passes `config core.autocrlf false` in `sparse_clone`; any other clone-then-hash script needs the same. After a refresh verify one row end-to-end: `sha256(stored latest/workflow.yml) == sha256(raw.githubusercontent.com/<owner>/<repo>/main/.github/workflows/<file>) == meta.evidence.workflow_yml.sha256`. Also restore the original indentation (1- or 2-space) after a tool re-dumps `meta.json`, or files with 2-space indent come back as whole-file reflows.

## 7. A validator invoked from the repo root must resolve the nested corpus root itself

The GHACTIONS layout has the corpus at `eltonaguiar/findtorontoevents_antigravity.ca/` (holding `INDEX.json` and `WORKFLOWS/<slug>/meta.json`) while the repository root also carries a stale `INDEX.json` copy and a `WORKFLOWS/` directory that holds only report folders. CI runs `python3 tools/validate_corpus.py .` from the repo root, so every corpus-level check that reads `root/INDEX.json` + `root/WORKFLOWS` silently measured the wrong tree and printed vacuous INFO lines forever (`0 of 0 reviewed workflows`, `0 reviews examined the run INDEX.json currently lists`) while the same tool pointed at the corpus directory reported 430 reviewed workflows, 63 verdict disagreements and 256 green rows with no run id. Resolve the corpus root with a helper (use the nested directory when it contains `WORKFLOWS/` + `INDEX.json`, else fall back to `root` so root-level fixtures still work) and pass it to `green_verified_without_run_id`, `review_divergence`, `review_staleness`, `index_drift` and `bad_verdicts`. A validation output claiming `0 of 0 reviewed workflows` on a corpus with hundreds of reviews is a wrong-root symptom, never a clean result.

Four regex/selection bugs ride along in the same file and each makes a real check report zero:
- `RUN_ID = re.compile(r"\b48\d{9}\b")` matches only 48xxxxxxxxx; run ids have rolled into 49/50/51xxxxxxxxx. Use `r"\b[45]\d{10}\b"` (same fix as `check_claim_integrity.py`).
- Choosing the "latest review" by `sorted(os.listdir(reviews))` is not chronological: `hermes-deepseek-flash_2026-12-09.md` sorts after `REVIEW-EVIDENCE-2026-12-22-*.md` (`h` > `R`), so hundreds of rows reported a 2026-12-09 verdict as current. Prefer `latest/REVIEW.md`; otherwise sort `reviews/` by the `YYYY-MM-DD` date embedded in the filename, with the name as tie-break.
- `REVIEW_VERDICT = re.compile(r"\*\*Verdict:\s*([A-Z_]+)\*\*")` misses `**Verdict:** SILENT_FAILURE` (colon inside the bold). Use `r"\*{0,2}Verdict:?\*{0,2}\s*:?\s*\**([A-Z][A-Z_]{3,})"`.
- `CITED_RUN = re.compile(r"run id: `(\d+)")` matched 0 of 449 `latest/REVIEW.md` files — the corpus writes run ids as `**Run:** 50850749631`, `**Run:** [48675209488](url)` or `run 50881698120`. Use `r"(?:\*\*Run:\*\*\s*\[?|run id:?\s*`?|\brun\s+)([45]\d{10})"` (case-insensitive).

The canonical copy in `scripts/validate_corpus.py` carries all of these; copy it rather than re-deriving.

## 8. Never probe `tools/*.py --help` blindly, and keep the shared checkout clean

Not every script in `tools/` has argparse. Measured: `tools/reconcile_latest_runs.py --help` ignores `--help`, starts a live reconcile and rewrites `meta.json.last_completed_run` / `workflow_state` for every drifted row (97 files in ~3 s before the timeout killed it), and only writes its drift report at the end — so an interrupted probe leaves the shared checkout dirty with partial data. Before probing a tool, read its `if __name__` / argparse block (or source the file), or call it in a throwaway detached worktree (`git worktree add --detach <dir> origin/main`). The shared `GHACTIONS-wt` checkout is also used by cron sessions (`gha-review-continue-hermes-deepseek-flash`, `fleet-continue-20m`, ...): do your own work in a dedicated worktree, restore any files you touched by accident (`git checkout -- .`), and verify `git status --short --untracked-files=all` is empty there before and after.
