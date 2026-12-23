# Zero-job signatures, run windows, and cache evidence

Three diagnostics that each cost a round trip to learn.

## 1. A run named after its FILE PATH is an unparseable workflow

Symptom: `conclusion=failure`, `jobs` count 0, and the run's `name` is the workflow's path
(`.github/workflows/foo.yml`) instead of the workflow's `name:` field.

That combination means GitHub could not load the workflow **at that commit** — the document is
invalid or contains unresolved merge-conflict markers. Nothing executed, so there is no failed
step and `--log-failed` is empty. Nothing is wrong with `main` unless `main` carries the same file.

Diagnose at the exact SHA, not at HEAD:

```bash
git show <sha>:<path/to/workflow.yml> | grep -c '^<<<<<<<\|^=======\|^>>>>>>>'
```

A handful of markers (nested ones are common) is the whole answer: `<<<<<<< HEAD` in a workflow
file breaks the YAML, and GitHub degrades to a path-named, zero-job failure.

Consequences worth stating in the report:

- One bad push can produce dozens of these in the same minute — count the burst as **one incident**.
- The defect lives on the pushed branch, not in the repo's workflow logic. Verdict the workflow
  `PROVISIONAL_GREEN`/`TRANSIENT` on `main`, and put the residual risk where it belongs: name the
  branch, the SHA, and the marker count, because a further push to that branch re-breaks it.
- The same branch can be broken while `main` is clean, so a PR from it is the hazard — not a merge.

## 2. A run-count window is not a time window

"The guard reports 0/300" is not evidence about an event a day ago. In a high-churn repo the last
300 runs can span **under half an hour** (measured: 100 runs across 8 minutes). Always convert:

```bash
gh api repos/<o>/<r>/actions/runs?per_page=100 --jq '[.workflow_runs[]|.created_at] | [.[-1], .[0]]'
```

If the span is minutes, a count-based guard is a *liveness* check, not a historical one, and citing
it for an old event is a category error. Say which window the evidence covers and close the old item
on its own cause instead.

## 3. `cache: 'pip'` is inert without a dependency file

`actions/setup-python` with `cache: 'pip'` keys the cache off a dependency file
(`requirements*.txt`, `pyproject.toml`). Workflows that install ad hoc —
`run: pip install pandas numpy requests aiohttp` — have nothing to hash, so setup-python caches
nothing **and logs nothing**. A workflow that merely contains `cache: pip` may not be caching at all.
Proof shape: the run shows neither `Cache restored from key` nor `Cache not found for input keys`.

For ad-hoc installers, add an explicit wheel cache before the install step:

```yaml
- name: Cache pip wheels
  uses: actions/cache@v6
  with:
    path: ~/.cache/pip
    key: pip-${{ runner.os }}-${{ hashFiles('**/requirements*.txt') }}-wheel-v1
    restore-keys: |
      pip-${{ runner.os }}-
```

Placement: **after** `setup-python`, **before** the install step, inside the same job. With no
requirements file the key is constant per OS, which is fine — pip validates versions, so a stale
wheel set is consulted, not trusted.

### Verify a cache by the restore line, and expect the first run to miss

The only evidence a cache works is the runtime line `Cache restored from key: <key>` in a
post-merge run. A first run after adding the cache logs `Cache not found for input keys: ...` and
that is correct behaviour — it saves at the end. So: hold the verdict at `PROVISIONAL_GREEN` until a
restore appears, and do not call a merge a win.

Also check *which* cache restored. `Cache restored from key: setup-python-...-pip-...` is
setup-python's own dependency cache, not the wheel cache you just added; counting it as your win
double-counts the same fix.

### Finding the population

```bash
git grep -lE 'pip3? install' origin/main -- '.github/workflows/*.yml'
```

Subtract the files that genuinely hash a requirements file, and you have the real backlog. Do not
mass-edit hundreds of YAML files in one pass — batch them and assert per file that YAML parses, the
job count is unchanged, and the cache step sits between setup-python and the install.
