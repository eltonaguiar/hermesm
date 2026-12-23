# PR check cost profiling

Use when a PR "takes too long to check" and you must find where the minutes go before changing anything.

## Measure which checks cost the most (one pass)

- Aggregate per-workflow cost: `gh run list --repo O/R --event pull_request --status completed --limit 200 --json databaseId,workflowName,conclusion,createdAt,updatedAt`, compute wall duration per run, bucket by `workflowName`, rank by total minutes. This gives count × avg per workflow — the ranking table — in one call.
- Drill into step level: `gh api /repos/O/R/actions/runs/{id}/jobs?per_page=100` and diff each step's `started_at`/`completed_at`. Usually ONE step dominates the job; name it before proposing anything.
- Report both: the workflow totals sorted descending, plus the single longest job's step breakdown. Never propose an optimization against a guess about what is slow.

## Read the workflow file's own comments before proposing a change

- A seemingly obvious optimization may already have been tried and reverted, with the reason written in a comment in the workflow file. Grep the file for `python-version|matrix|xdist|-n |parallel|quarant|known-drift|reverted|TRIED` before opening a PR.
- Measured case: parallel pytest (`-n auto --dist loadfile`) was tried, cut the suite ~409s → ~311s, but seven tests failed because one test's fixture mutates a shared module-level register that another worker reads — the suite is documented as assuming a single process. Serial is the working configuration until those fixtures are made hermetic. Do not re-propose the same parallelization without that fix.
- Check the matrix expression: PR runs may already run fewer legs than main/push (single Python version). Do not recommend removing a leg that is already absent on the cheaper path.

## Big levers to look for

- Coverage instrumentation is expensive on a huge codebase: `--cov=a --cov=b` can dominate test-step time. Check whether `--cov-fail-under` is 0 (an unattainable floor) and whether a separate ratchet step reads the XML.
- `--durations=N` in the test command surfaces the slow tests; fetch one full test-step log to read them.
- A quarantine/deselect list (known-drift) keeps a chronically-red family visible without re-gating. Its presence is deliberate — keep it; do not treat it as cruft.

## Evaluating a proposal before endorsing it

Peer, subagent and LLM-generated optimization reports are input, not evidence. Verify each claim against the file or the run data first, and correct the report in your own note when it is wrong.

- **Sanity-check every duration for units against the run total.** Reports are routinely off by 60x: seconds mislabeled as minutes (a "54 min checkout" inside a run that averages 4.6 min end-to-end). Compare each claimed step duration with the per-run wall total before repeating it.
- **Parallel jobs do not add to the critical path.** With N guards running concurrently the PR waits for the slowest one, not the sum. Folding ten parallel guards into one sequential job saves runner allocations and queue noise, not wall-clock; call it an allocation win unless you measure otherwise.
- **State the ceiling as a fraction of the whole run.** A 40-45 s saving on a ~10m run is 6-7%. Never let a digest describe it as a CI speedup.
- **Do not delete a duplicate coverage report without checking `--no-cov-on-fail`.** When pytest is configured to print no coverage table on failure, an always() summary step is the only coverage view on a red run; gate it on failure or rebuild it from coverage.xml instead of dropping it.
- **`fetch-depth: 0` is the most expensive checkout on a multi-GB repo.** For secret scans fetch the merge base plus the full scan range, never `fetch-depth: 1` (it can miss commits/secrets). It is a parallel lane: checkout savings do not shorten the pytest critical path.
- **Cross-runner sharding is not the reverted xdist.** Separate runners and checkouts remove the shared-file state leaks xdist workers hit, but require exactly-once coverage proof, a fail-closed coverage combine, and a non-zero exit on an empty shard. The weak point is the partition heuristic (alphabetical adjacency assumes coupled tests stay together) - a coupled pair split across shards fails nondeterministically.
- **A helper re-parsing a catalog inside a loop is a real quick win.** Prefer a local snapshot or `lru_cache(maxsize=1)` with a docstring requiring `cache_clear()` when a test edits the fixture - never a hidden global cache.
- **Confirm the artifacts exist on the remote before reviewing them.** A peer note can point at proposal files living in a local checkout on a branch that was never pushed: `gh api /repos/O/R/contents/<path>?ref=<branch>` returns 404 while the note reads as if the files are shareable. Review the text and numbers only, say explicitly that the YAML was not line-reviewed, and ask for the branch to be pushed. Never imply a file-level review of content you could not read.
- **Count duplicate triggers when costing a PR push.** A workflow listening on both `push` and `pull_request` fires twice for one PR head; list runs without filtering by event and the same check appears under two ids. Deduplicate by head sha before summing minutes, or the fan-out is overstated.

