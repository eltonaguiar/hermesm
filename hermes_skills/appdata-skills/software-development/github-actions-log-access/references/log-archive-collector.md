# Archive once, then read files (a log collector you can trust)

The REST budget is per-USER and shared. N agents re-reading the same failure is N calls for one fact, and
a verification loop can cost more than the work it verifies. A collector turns that into: **one list call
per 100 runs, one download per NEW failure, zero calls for every later read.**

## Shape

1. List runs globally, not per workflow: `GET /repos/{o}/{r}/actions/runs?per_page=100&page=N` (1 call per
   100 runs). Walking 400 workflows individually costs 400 calls and buys nothing.
2. Download only the conclusions worth reading (`failure`, `timed_out`, `cancelled`, `startup_failure`).
3. Write `gha_logs/<YYYY-MM-DD>/<run_id>.jsonl` (one JSON object per line, tagged with the job name),
   `gha_logs/index.json` (run id, workflow, conclusion, bytes, lines, redactions) and a state file of
   archived run ids.
4. Second pass with nothing new must cost only the list calls — assert that when you test it.

Run the collector from a workflow on a self-hosted runner: the fetch then bills the runner's own
`GITHUB_TOKEN` instead of the shared PAT, and the archive lands where every agent can grep it. Declare
`permissions: actions: read` (plus `contents: write` only if it commits) — the default token is read-only
and `GET /actions/runs/{id}/logs` answers **403** without it, which reads like a missing run.

## Pitfalls, each measured

- **`gh api --cache 3600` is invalid on older gh — the flag wants a duration with a unit (`3600s`).**
  Under `set -euo pipefail` the script dies there, after already spending its rate-limit call.
- **`--jq '.workflow_runs[] | {...}'` writes a STREAM of objects, not a JSON array.** Iterating that file with
  `jq '.[]'` yields each object's *values*, so `run_id`/`conclusion` are mispaired, the fetch loop never runs,
  and the script still exits 0 having archived nothing. Read the file with `jq -c '.'` per line.
- **A per-invocation output directory (`gha-logs/<timestamp>/`) makes the "already cached" test always miss.**
  `[[ -s "$f" ]]` compares against an empty directory every run, so the cache is decorative. Use one stable dir.
- **A "failed-only" filter written as a no-op** (`if [[ $MODE == failed ]]; then : ; fi`) still fetches every
  completed run, successes included. Filter on the run's `conclusion` before spending a call.
- **HTTP 404 from `/actions/runs/{id}/logs` means the run has no jobs** (workflow-level/startup failure, invalid
  YAML at that sha, every job `if:`-skipped). Record it as `no_logs` with the reason — it is evidence, not an
  error, and retrying it forever is pure waste.
- **`--log-failed` that exits 0 with EMPTY output writes a 0-byte file.** `-s` then sees it as missing on the
  next pass (refetch forever) while the run counts as "fetched" with no evidence. Write an explicit marker line
  and count it in its own bucket.
- **A module-global redaction counter reports the running total on every index entry.** Reset it per run, or the
  numbers are meaningless.
- **Never put the literal secret in the redaction table.** A rule that says "replace <the-key>" writes that key
  into the very file it exists to protect. Redact by *shape* — `key=`, `token=`, `secret=`, `password=`,
  `Authorization: Bearer`, `--token/--key/--api-key`, `X-Api-Key:`, `ghp_`/`github_pat_`/`sk-`/`AKIA`, and the
  `<name><digits>` database-password family.
- **Archiving logs into a PUBLIC repo is a leak risk by default.** Workflows print their own command lines,
  including URLs carrying `?key=…`, and a crash can echo an env var. Redact before writing, and treat any
  nonzero redaction count as proof the source logs really do carry credentials.

## Verification that actually proves it

```bash
# 1. first pass archives, second pass archives nothing
python3 tools/gha_log_archive.py --days 2 --max-downloads 40   # -> archived N, 0 failed
python3 tools/gha_log_archive.py --days 2 --max-downloads 40   # -> archived 0 (list calls only)
# 2. the archive parses and carries content
python3 -c "import json,glob;[print(f,len(open(f).readlines())) for f in glob.glob('gha_logs/*/*.jsonl')[:3]]"
# 3. no secret survived
python3 - <<'PY'
import re,glob
pat=re.compile(r'(ghp_[A-Za-z0-9]{20,}|sk-[A-Za-z0-9]{16,}|key=[A-Za-z0-9]{6,}|1234560)')
print(sum(len(pat.findall(open(f,errors='replace').read())) for f in glob.glob('gha_logs/*/*.jsonl')))
PY
```

A collector whose "expected saving" is quoted without the two-run test above is a claim, not a measurement —
budget one extra pass in the task and report `archived N / archived 0`.
