# Is the green real? Verifying that a run actually did the work

A green conclusion means "no step returned non-zero". It says nothing about whether the
work happened. Two separate checks, both mandatory before you write a verdict:

1. **False success** — did a step fail while the run stayed green?
2. **Inert configuration** — is the thing you added (a cache, a probe, a guard) actually doing anything?

---

## 1. False success: scanning logs without fooling yourself

Actions echoes the entire `run:` block at the top of each log group. Literal text in that
echo is indistinguishable from runtime output if you only grep for the string:

- a `grep -qE "(1045,|Access denied"` guard prints `1045` on **every** run, matched or not;
- an explanatory comment containing `##[error]Process completed with exit code 128` counts as a
  `##[error]` hit;
- an `if ! python3 x.py; then echo "::warning …"; fi` branch prints its warning text whether or
  not the branch executes.

**Rule: before reporting any log hit, classify it.** A real runtime line carries a timestamp
prefix (`2026-…Z` / `12:34:56.789`) and belongs to the step that failed. Echoed script text sits
in the `##[group]Run …` preamble without one. If the step's conclusion is `success`, the hit is
almost certainly echo — go find the step that actually failed (`--log-failed`) instead of trusting
the first match.

**Rule: read the exception, not the word.** `Traceback (most recent call last)` followed by
`TypeError: '<' not supported between instances of 'NoneType' and 'str'` is evidence; the bare
word `ERROR` in a comment is not.

**Rule: a green run is not proof the module ran.** Per-module `try/except` runners
(`… except Exception as e: traceback.print_exc()` … then exit 0) leave the workflow green while
the scored/computed output is silently missing its sections. Where a runner reports
`modules_ok/modules_run`, read those numbers, not the conclusion.

### Fleet sweep recipe (catches crashes nobody filed)

Intended for a supervised fleet where most workflows are quiet:

1. Pull the newest **successful scheduled** run per workflow, deduped by workflow name. Cap the
   window (e.g. the most recent 100 successes) and **state the window** — at a high run rate 100
   runs can be ~1 hour, so a workflow whose last success is older is simply not covered.
2. Per run, scan the full log for `Traceback (most recent call last)` and `##[error]`.
3. Classify every hit with the rules above before counting it.
4. Report `scanned / real / false-positive`, and name the false positives — a clean sweep is only
   credible if you say what you had to reject.

---

## 2. Inert configuration: prove the thing works, not that it exists

`cache: 'pip'` on `actions/setup-python` keys the cache off a **dependency file**
(`requirements*.txt`, `pyproject.toml`). Workflows that install ad hoc:

```yaml
run: pip install pandas numpy requests aiohttp
```

have nothing to hash. setup-python then caches nothing and **logs nothing** — the directive is
present, the cache does not exist. A workflow "having a cache line" is not a workflow being cached.

**Rule: verify a cache by its log evidence, not its YAML.** The only proof is a runtime line
`Cache restored from key` (hit) or `Cache not found for input keys` (miss). A run showing
**neither** means setup-python skipped caching entirely — check for a dependency file before
believing the cache works, and never report a merged cache change as a performance win until a
follow-up run shows a restore.

**Rule: for ad-hoc installs use a wheel cache, which needs no dependency file:**

```yaml
- name: Cache pip wheels
  uses: actions/cache@v6
  with:
    path: ~/.cache/pip
    key: pip-${{ runner.os }}-${{ hashFiles('**/requirements*.txt') }}-wheel-v1
    restore-keys: |
      pip-${{ runner.os }}-
```

Placed **after** `setup-python` and **before** the install step, in the same job. With no
requirements file the key is constant per OS — acceptable because pip validates versions, so a
stale wheel set is consulted, not trusted.

**Rule: never mass-edit workflows in one pass.** Indentation, step placement and job boundaries
differ per file; a text insertion that ignores the owning job silently lands a step in the wrong
place or breaks the YAML. Batch ~20 files, and for every batch assert all three of: YAML parses
with one job, the new step's position relative to its neighbours is correct, and a later run
shows the intended log line. Track the remainder in an issue rather than declaring victory over a
population you only partly changed.

---

## 3. Quantify a backlog before calling it a defect

A metric that grows monotonically and exits 0 is a data-hygiene signal, not a runtime failure.
Before filing, decompose it: some populations are structurally impossible to satisfy (per-post or
source-scoped keys can never have a backtest counterpart), and counting them makes the number
unconvergeable. Split structurally-impossible entries from real gaps in the issue, give the trend
(`668 → 722 → 724` with timestamps), and say which slice the number should measure.

If a metric needs to fail rather than warn, put the threshold behind an explicit flag
(`--max-orphans`) so the caller chooses the posture; do not silently convert a long-standing
backlog into a red build for everyone.
