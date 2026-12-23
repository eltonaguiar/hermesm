# Shell contracts inside workflow steps

Rules learned from real red runs; each one cost a job.

## `gh api --jq` puts the JSON error body in your variable

On any non-2xx response `gh api` prints the error JSON to stdout and `--jq` is
not applied. With the usual `fork="$(gh api ... --jq .x 2>/dev/null || true)"`
the variable ends up holding prose, is non-empty, and every later `[ -n ]`
test says "success".

Real case: the Protected Path Guard asked the compare API for
`merge_base_commit.sha` on a PR cut from a 1,641-commit branch. GitHub answered
422 "this diff is taking too long to generate"; the guard assigned that JSON to
`base`, and the next step died at its own hex check with a job failure on a
branch that deleted nothing.

Fix shape: validate the shape before use, and treat a bad value as absent.

```bash
if ! printf '%s' "$sha" | grep -Eq '^[0-9a-f]{40}$'; then
  [ -z "$sha" ] || echo "::warning::no sha returned: $(printf '%.80s' "$sha")"
  sha=""
fi
```

Generalise: any value that must be a sha, a number, or an enum gets a shape
gate between the call that produces it and the call that consumes it.

## Test the step, don't inspect it

A static grep for "the check exists" passes after someone moves the check below
the assignment it protects. Extract the shipped block between sentinel comments
and execute it under `bash -euo pipefail` with the failing input, asserting the
resulting variable and exit code. Keep the extraction sentinels in the workflow
(`# BEGIN <name>` / `# END <name>`) so the test cannot drift from the file.

Windows hosts resolve `bash` to WSL or a bundled shim that refuses the script;
probe candidates (`shutil.which`, `C:\Program Files\Git\bin\bash.exe`) and skip
with an explicit SKIP line rather than reporting a false failure.

## `set -u` plus a half-merged block

When two branches both edit a step, the merged text can expand a variable above
its assignment. `set -u` then aborts with `<name>: unbound variable` before any
logic runs. Initialise every variable at the top of the step and add a static
"expand-before-assign" scan (see `tests/test_guard_no_unbound_expansion.py` in
findtorontoevents_antigravity.ca for a working 60-line version).
