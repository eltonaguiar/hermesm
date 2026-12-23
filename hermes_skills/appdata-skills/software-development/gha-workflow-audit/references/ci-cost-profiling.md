# CI cost profiling and vetting optimization proposals

Use when asked "why is CI slow" or "can we optimize these checks", and before endorsing anyone else's optimization proposal (human, peer agent, or an AI consultation).

## 1. Measure before opining

Per-workflow PR cost (rank by TOTAL, not average alone):

```bash
gh run list --repo <owner/repo> --limit 200 --event pull_request --status completed \
  --json databaseId,workflowName,conclusion,createdAt,updatedAt
```

Compute `updatedAt - createdAt` per run in code and sum per workflow. A workflow at 12m average across 17 runs dominates the critical path even if another has a higher single-run max.

Step-level breakdown of one run:

```bash
gh api /repos/<owner/repo>/actions/runs/<run_id>/jobs?per_page=100
```

Read `steps[].name`, `conclusion`, `started_at`, `completed_at`. One step usually owns most of the job (e.g. the pytest step at ~85% of the job). Optimize that step or nothing.

## 2. Read the workflow file's own comments first

A long-running workflow usually carries comments explaining what was already tried. They are the authority over any outside proposal:

- A parallelization attempt may be documented as tried and reverted because tests share mutable module state (a fixture mutates a module another worker reads). Re-proposing it without isolating that state is a regression, not a win.
- `cancel-in-progress` may be documented as deliberately set to `false` after it caused pile-ups of pending runs. Check before proposing `true`.
- `queue: max` combined with `cancel-in-progress: true` is a workflow validation error. Never propose both.

Grep the file for `concurrency`, `cancel-in-progress`, `queue`, `xdist`, `-n auto`, `matrix`, `fetch-depth`, `actions/cache`, `pip install` before agreeing with any proposal.

## 3. Check what the matrix actually expands to

A matrix entry can be expression-gated per event (e.g. one interpreter on `pull_request`, two on `push`/`schedule`). "Add a matrix to parallelize" may add runner cost without adding parallelism. Read the `python-version:` expression, not just the `matrix:` key.

## 4. Verify subagent / peer claims against the YAML before repeating them

Delegated reviewers report durations that are often unit-mangled (seconds labelled as minutes). Sanity-check every number against the per-run aggregate: a "54-minute checkout" cannot exist inside a 4.6-minute average run. Then confirm each structural claim (fetch-depth, cache presence, install lines) by reading the actual file. Post only the verified subset, with the unit correction stated explicitly.

## 5. Express the ceiling honestly

Savings are a fraction of the total run, and the dominant step does not shrink:

- State `Ns saved of a ~Mm run = X%`, and name what does NOT improve (the pytest step).
- Never describe shaving a summary step as "a CI speedup".
- Parallel-lane savings (a checkout in a separate job) are not additive with critical-path savings.

## 6. Per-step pitfalls worth knowing

- **Coverage summary step**: if pytest runs with `--no-cov-on-fail`, a red run prints no coverage table at all, so an `always()` `coverage report` step is the only coverage view on failure. Gate it on failure or summarize from `coverage.xml`; do not simply delete it.
- **`fetch-depth: 0`**: full-history checkout on a large repo can cost 10-18 minutes by itself. Prefer depth 1 where the tool only needs a diff. For secret scanning, fetch the merge base plus the range and keep diff-aware scanning; never blind `fetch-depth: 1` (can miss commits/secrets).
- **Downloaded binaries** (linters, scanners fetched from GitHub releases each run): cache them keyed on version.
- **Uncached pip installs of lint-only tools**: cache the wheel or use a prebuilt binary.
- **Repo-scale costs** (merge-base fetch on a repo with hundreds of thousands of commits): acknowledge as unavoidable rather than proposing a fragile cache.

## 7. Repeated YAML parsing inside tests

A contract test that loads every workflow file can re-load the whole catalog once per group/member inside a loop. Snapshot the parsed catalog once and index it; keep the assertions identical and do not add a process-global cache that hides fixture edits.
