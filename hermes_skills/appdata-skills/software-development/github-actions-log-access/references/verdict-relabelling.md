# Re-evidencing a stored verdict

A stored verdict ("SILENT_FAILURE", "RED", "GREEN_VERIFIED") is a claim about one run. Before repeating it,
or acting on it, re-read the current run and replace the claim's *mechanism* with lines quoted out of that log. In a
corpus where notes are written by many agents, the label is often right and the evidence under it has rotted into
something easier to assert.

## Order of operations (cheapest gate first)

1. **State.** `gh api /repos/{o}/{r}/actions/workflows/{file} --jq .state` -> `active` | `disabled_manually` |
   `deleted` (404 = file-less residue). A disabled or deleted workflow cannot fail: it is `BY_DESIGN`, and any
   real defect is recorded as the reason not to re-enable it. Do this for the whole non-green set in one pass;
   it is one call per row and catches contradictions a log read cannot.
2. **Date.** Latest run with the full ISO timestamp and the branch:
   `.../actions/workflows/{file}/runs?per_page=1&branch=main --jq '.workflow_runs[0]|.created_at+" "+.head_branch+" "+(.conclusion//"-")'`.
   Run ids are monotonic, so magnitude is a free age check.
3. **Jobs.** `total_count == 0` with `conclusion: failure` is a startup failure (unparseable YAML at that sha) -
   not this workflow's defect. Attribute it to the conflict/branch, and re-read on `branch=main`.
4. **Log.** Fetch the run and split echoed script from output by the literal `^[[` prefix (see SKILL.md). Then
   look for the specific lines the verdict needs: the count the note claims, the error class, or the side effect
   (commit sha, push range, uploaded files, `OK`/`WARN` probes).
5. **Write.** Verdict + mechanism + one quoted block + "what the next run must show". Keep the quote short enough
   to be a literal substring of that log.

## The four ways a stored verdict goes wrong

| shape | tell | correction |
|---|---|---|
| right worry, rotted evidence | the note cites a string the current log no longer contains | keep the verdict, replace the mechanism with today's lines |
| mechanism reversed | note says "zero X", log shows X present and Y at zero | keep the verdict, invert the mechanism (e.g. picks exist, outcomes do not) |
| mislabelled green | log shows the full working chain: signal emitted, file written, commit pushed | `GREEN_VERIFIED` |
| wrong kind | workflow is `disabled_manually`/`deleted`, or the "latest run" was a side branch | `BY_DESIGN` (+ re-enable reason), or re-read on `branch=main` |

A note that only says "job succeeded, 0 errors" is **not** evidence of any defect — that is a description of a
clean run. Treat such a note as unread, not as confirmed.

## Judging a green run that carries errors

- `WARN`/`##[warning]` beside a `200` is disclosed, not masked: a green run that names its own degraded endpoint is
  honest, so it is `GREEN_VERIFIED` with the caveat recorded, not `RED`.
- `RED` needs an error the run **does not** report as tolerable. Counting `::error` text that the script echoes is
  the classic false positive; count only annotations the runner emits.
- The most expensive silent failure is not "produced nothing" (obvious at every count) but "produced picks, resolved
  none" — a `0 trades` / `0 wins` line on a run that also reports dozens of signals. Read the outcome side of the
  pipe, not just the emission side.

## When the same note is wrong twice

Stop fixing rows one at a time and check the class: verify the live state of every row sharing the verdict, then
report the mislabel rate. A rate is a finding about the labelling method; three individually-corrected rows are
not.
