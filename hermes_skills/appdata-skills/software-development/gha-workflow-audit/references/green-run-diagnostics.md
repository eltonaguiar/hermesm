# Diagnosing green runs, zero-job runs, caches and "fixed" workflows

## A run named after its FILE PATH with 0 jobs = the workflow never parsed

Signature: `gh api repos/.../actions/runs/<id>` returns `"name": ".github/workflows/<file>.yml"`
(the path, not the workflow's `name:`), `jobs` total_count is `0`, conclusion `failure`.

Cause is usually the file itself at that exact commit, not branch protection or a runner problem. Read the
file at that sha and look for conflict markers, then parse it:

- `git show <sha>:.github/workflows/<file>.yml` and search the output for lines beginning `<<<<<<<`,
  `=======` or `>>>>>>>`;
- pipe the same output into a YAML parser and see it fail.

Unresolved merge-conflict markers make the YAML unparseable, so GitHub cannot build the job graph and records
a 0-job failure. One such push produced 34 simultaneous failures across unrelated workflows; the same files
parsed cleanly on `main` (1 job, 0 markers).

Consequences worth stating when adjudicating rows:
- these are **not** workflow defects and recur only if that branch is pushed again;
- the offending branch may still exist at the broken sha — check `gh api repos/.../branches/<b>` and its head,
  and say plainly that pushing to it re-breaks the same workflows (deleting it is an owner call);
- a PR-only conflict-marker gate never sees a direct push to a feature branch.

## "Clean over N runs" is not evidence until N is a time window

Convert the guard's sample to elapsed time before citing it. In a fast repo, 100 runs can span 8 minutes, so
a `--pages 3` guard covers ~25 minutes and says nothing about an event a day old:

```bash
gh api 'repos/O/R/actions/runs?per_page=100' --jq '[.workflow_runs[]|.created_at] | [.[0], .[-1]]'
```

Then adjudicate on the mechanism (what actually failed) rather than on the guard's green.

## A green run can finish with half its modules dead

Look for a module-count line and read it as a result, not decoration:

```
CYCLE COMPLETE: 2/4 modules OK
```

That run still concluded **success**, because the runner catches exceptions per module and exits 0. Any
traceback inside a green run is a silent failure until proven otherwise: pull `gh run view <id> --log`, find
`Traceback (most recent call last)`, and follow the last `File "...", line N, in <func>` frames to the real
failure. Grep the exception line separately — the runner's interleaved stdout puts frames and progress text on
adjacent lines, so the first match is often the wrong line.

## Fixing a swallowed-traceback bug: fix the CLASS, then prove RED

A `None`-safety bug in a swallowed module repeats in the same file. `.get(k, default)` supplies the default
only when the key is **absent**; a key present with value `None` still yields `None`, and then any of these
blow up:

| pattern | failure |
|---|---|
| `sorted(xs, key=lambda p: p.get("f", ""))` | `TypeError: '<' not supported between 'NoneType' and 'str'` |
| `p.get("f", "")[:10]` | `TypeError: 'NoneType' object is not subscriptable` |
| `p.get("f", "").lower()` | `AttributeError: 'NoneType' object has no attribute 'lower'` |

Find every instance in the file before shipping — search for a `.get(` call immediately followed by a subscript,
a slice, or a method call, and for `sorted(` with a `.get(` key. Fix with `str(x or "")` for text and
`float(x or 0)` for numbers.

Then extend the regression test with a `None` case and run it against **unpatched** code first: a test that only
passes proves nothing. Revert the module, watch it fail with the production error, restore, watch it pass.

## Cache config present does not mean caching happens

`cache: 'pip'` on `actions/setup-python` keys off a **dependency file**. Workflows that install packages ad hoc
without a requirements file have nothing to hash, so the action caches nothing and logs nothing — the line is
inert and invisible. Verify from the log, never from the YAML:

```bash
gh run view <id> --log | grep -cE 'Cache restored from key|Cache not found for input keys'
```

Zero hits means no cache activity at all. For ad-hoc installers, add an explicit wheel cache **after**
`setup-python` and **before** the install step:

```yaml
- name: Cache pip wheels
  uses: actions/cache@v6
  with:
    path: ~/.cache/pip
    key: pip-${{ runner.os }}-${{ hashFiles('**/requirements*.txt') }}-wheel-v1
    restore-keys: |
      pip-${{ runner.os }}-
```

Only call it working once a scheduled run logs `Cache restored from key`.

## Validating YAML is not validating the script inside it

A `run:` block is shell text. A Python one-liner passed with `-c` inside a double-quoted shell string has its
quotes consumed by the shell, so the YAML-escaped source is not what runs. Before compiling an extracted body,
apply the shell's own unescaping (each escaped double quote becomes a plain double quote) and compile that
instead — otherwise the check measures a string the interpreter never sees. Editing such a body? Write the
escaped form the rest of the file uses, not the bare form.

For multi-line `run: |` blocks, extract each block and run `bash -n` on it. Invoke git-bash's `bash.exe` by
absolute path: a bare `bash` can resolve to WSL's shell, which then fails on Windows-style paths with
`No such file or directory`.

## Verifying a fix: the merge is not the evidence

1. Confirm the fix is in the run's commit: fetch the raw file at `head_sha` and assert the fixed text is
   present. A run that started before the merge will not contain it — compare timestamps rather than assuming.
2. Read that run's log for the **absence** of the traceback (and for the module-count line improving).
3. Only then change the verdict.

If the log still shows the error on a sha that does contain the fix, the cause is a **different** instance of
the same class — go back to the scan, do not re-report the fixed one.

## Tracker rows: read before you overwrite

Before changing a verdict cell, read the row's note column. Another reviewer's note often records a different,
still-valid concern (for example runtime headroom against a job timeout). Keep their concern, change only what
your evidence supports, never overwrite their agent/name column, and verify with a read-back of the full row.
