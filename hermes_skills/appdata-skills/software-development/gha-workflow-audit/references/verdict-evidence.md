# Verdict evidence rules (what a run log actually proves)

Use when assigning GREEN / SILENT_FAILURE / MASKED / RED / PARTIAL_PUBLISH / INSUFFICIENT_EVIDENCE to a workflow run.
The failure mode this file exists to prevent: confidently calling a workflow GREEN off evidence that never tested the
part that was broken.

## The three rules that decide most verdicts

**1. A commit line proves the PRODUCER ran; it never proves the CONSUMERS did.**
`[main abc1234] ...` and `Wrote/Saved <path>` say one write happened. If the workflow has more than one write path (audit
DB push, outcome resolution, FTP deploy, notification), read each step's outcome separately. Workflows whose product is a
*verdict* - a gate, circuit breaker, threshold check, audit - must be judged on the verdict line itself, because a wrong
comparison still prints, still exits 0, and still commits.

**2. `continue-on-error: true` means the step cannot fail the job.** Any workflow carrying it on a step that writes data
has, by construction, a blind spot in its conclusion. Grep the YAML for `continue-on-error` before trusting a green run,
and name the specific step in the review. Removing it is a real fix (and will turn some green runs red - that is the
point).

**3. `|| true` and `cmd || echo "..."` are declarations that failure is acceptable.** They hide missing artifacts and
failed cleanups. A warning that names the missing path is strictly better than silence; a warn is not a fix, so record
whether the job now warns or now fails.

## Trap catalogue - patterns that read as evidence but are not

| What you see in the log | What it usually is | How to confirm |
|---|---|---|
| `##[error]` / `::error ...` lines | often the SOURCE of a guard being echoed (`print("::error::...")`, `echo "::error::..."`) | check whether the line starts with `echo`/`print(` or appears inside a `##[group]Run` block; then find the arm that actually executed |
| `# "..."` inside a `##[group]Run` block | a COMMENT documenting an old bug, not a current one | look for the `#` and for prose like `until <date>` / `fixed <date>` |
| no `[main <sha>]` line | product may be an uploaded ARTIFACT or a DB write | grep `Artifact .* uploaded`, `upsert affected N rows`, `rows=`, `inserted N` |
| `0 picks` / `0 rows` / `Wrote 0` | could be an honest zero OR a silent no-op | count the input side: `scanned=N`, `Got N symbols`, `ingested ... klines`. Scanned>0 with written=0 is honest; a scan that never iterates is not |
| `0 rows` scattered through a big log | possibly normal for a subset | count non-zero occurrences: 274 of 350 upserts non-zero is a working job a naive grep would condemn |
| job green, no step output at all | nothing was proven | `INSUFFICIENT_EVIDENCE`, not GREEN. Silence is not health |
| Traceback present | may be caught by a wrapper (`result = run_func()` in a try) | if the job is green, the module's product is silently absent -> `MASKED`, and name the module |

## Verdict definitions used consistently

- `GREEN_VERIFIED` - product demonstrably produced (commit, file write, DB counts, or artifact upload).
- `SILENT_FAILURE` - job green, product absent or explicitly skipped (`not found - skipping`, `skipped`, empty output).
- `MASKED` - job green because other paths succeeded while ONE component failed silently (dead ML path, one asset class, one DB step). Reserved for a partial death hidden by a healthy sibling.
- `PARTIAL_PUBLISH` - work done, publish step failed, job still green (`All 8 push attempts failed` logged as `non-fatal`).
- `RED` - run concluded failure or a traceback reached exit.
- `INSUFFICIENT_EVIDENCE` - the log cannot support any claim (no step output, log not downloadable, run still in progress). Also correct when a downstream effect (FTP/DB) is not echoed by the log at all.
- `BY_DESIGN` - cannot run by configuration (`state: disabled_manually` in the Actions API, dispatch-only helper, retired file).
- `NEVER_RAN` - no workflow record in the Actions API at all (file removed or renamed).

## Stale evidence

When two reviews disagree, **compare run IDs, not file mtimes**. A file named `REVIEW-EVIDENCE-<date>` that cites an OLDER
run than a later review loses, even if it is more detailed. Re-adjudicate from the newest completed run and say in the
review which run superseded which.

A run whose `conclusion` is `null` is still in flight. Do not download, do not judge, do not call the log a corruption -
check the workflow's own run history for its typical duration first (some workflows legitimately run 35-60 min).

## Workflow lookup traps

- Resolve slug -> workflow **by listing workflows and matching filename case-insensitively**, then use the numeric workflow
  id. Substituting the slug into `/actions/workflows/<slug>.yml` 404s whenever the file has mixed case.
- The workflow list is paginated (~435 entries in a large repo); reading only the first page silently marks most
  workflows "not found".
- Check the `state` field (`active` / `disabled_manually`) before reading any log: a disabled workflow's verdict is
  `BY_DESIGN`, and rows claiming GREEN for disabled workflows are wrong by construction.
