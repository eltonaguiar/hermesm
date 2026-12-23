# Log-signal false positives: echo, shallow clones, honest skips

Three ways a log scan produces a confident wrong verdict. Check each before writing one.

## 1. Echoed gate source is not a failure

The runner echoes every `run:` block into the log before executing it, indented and timestamped. Those lines contain the
gate's own failure branches — `BUILD FAILED:`, `for f in failures:`, `raise ValueError(tok)`,
`echo "::error title=npm ci failed::exhausted 3 attempts"`. A naive `FAILED` / `::error` / `Traceback` counter scores
them as defects on a perfectly clean run.

- Match only output, not the echoed block: skip lines that are indented under a `##[group]Run …` header, and skip
  anything that begins with `echo`, `print(`, `raise`, `if `, `for ` after the timestamp is stripped.
- A gate that prints a failure phrase also prints its success phrase. Quote the success one — `BUILD OK: …`,
  `invalid: 0`, `0 syntax error(s)` — because that line proves the gate reached its end.
- A review that reports "N error lines" and then concludes "no failure marker" is describing this artifact, not two
  contradictory findings. Resolve it in the note: name the echoed strings and the count drops to zero.

## 2. A shallow or blobless clone invents mass additions

`git show --stat <sha>` reports **every file as added** when the commit's parent object is missing, which is exactly
the state of a `--depth N` / `--filter=blob:none` clone at its graft boundary. A `[skip ci]` data-bot commit then looks
like it re-added hundreds of workflows and tens of thousands of files.

- Before quoting any `--stat` or `--oneline -- <path>` history, prove the parent exists:
  `git cat-file -e <sha>^` (non-zero = absent = the stat is fiction).
- `git rev-parse --is-shallow-repository`; deepen with `git fetch --deepen 400 origin <branch>` and re-run the stat.
  After deepening, the same commit typically shows 4 files and 0 workflows.
- The tell in the other direction: a commit that touches a suspicious number of *unrelated* paths is almost always the
  boundary, not a rogue bot. Do not publish "bot clobbered the tree" from it.

## 3. A skipped step is honest only when the trigger is verifiable

`##[notice] … ruff style gate skipped` / `no Python files changed (base=<sha>)` is a legitimate conditional skip when
the push really carried no matching file. Verify against the commit rather than trusting the notice:
`gh api repos/<owner>/<repo>/commits/<sha> --jq '.files[].filename'` — zero `.py` files for a one-file `.json` push
makes the skip correct, and the notice plus the step-summary line means a green badge cannot be read as "style passed".

## Minimum evidence a verdict must carry

1. `run_id`, event, head sha.
2. One quoted line that is *output*, not echoed source, and that names the thing checked (counts, parse totals, an
   explicit OK/FAILED verdict line from the gate itself).
3. The side effect it proves (files parsed, payloads validated, artifact written).
4. Any conditional skip named with its trigger, or stated as unverified.
