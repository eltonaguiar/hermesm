# Verifying a workflow patch without spending CI

Four cheap gates to run before you open a PR that edits `.github/workflows/*.yml`. All four take seconds and catch the failure modes that otherwise cost a 10-minute CI round trip (or worse, a red scheduled run).

## 1. YAML parses

```python
import yaml
cfg = yaml.safe_load(open(path, encoding='utf-8'))
print('jobs:', list(cfg.get('jobs', {})))
```

A workflow that does not parse registers as "Invalid workflow file" and fans out as instant red on every branch that contains it — the single most expensive mistake in this repo class.

## 2. Extract every embedded Python heredoc and py_compile it

Workflow `run:` blocks often carry `python - <<'PYEOF' … PYEOF`. A syntax error there is invisible to YAML parsing and only shows up at runtime. Extract each block, dedent it, compile it:

```python
import textwrap, subprocess
lines = open(path, encoding='utf-8').read().splitlines()
ends   = [i for i, l in enumerate(lines) if l.strip().startswith('PYEOF')]
starts = [i for i, l in enumerate(lines) if l.strip().startswith("python - <<'PYEOF'")]
for s in starts:
    e = min(x for x in ends if x > s)
    src = textwrap.dedent('\n'.join(lines[s + 1:e]))   # s+1: skip the heredoc line itself
    open(tmp, 'w', encoding='utf-8').write(src)
    r = subprocess.run([py, '-m', 'py_compile', tmp], capture_output=True, text=True)
    print(s, r.returncode, r.stderr[-200:])
```

Off-by-one to avoid: slicing `lines[s:e]` includes the literal `python - <<'PYEOF'` line and yields `SyntaxError: invalid syntax` at line 1 — that is YOUR bug, not the workflow's. Body starts at `s + 1`. Heredoc markers may be `PYEOF`, `PY`, or `'PY'`; match what the file actually uses.

The same applies to editing: if you fix a helper that is duplicated in two `run:` blocks, grep the file for the function name and confirm there is exactly ONE textual match before string-replacing, or you patch the wrong copy (or none).

## 3. Reviewing a duplicated-helper bug (the `if not helper()` trap)

A helper that ends without a `return` yields `None`, so `if not helper(...): raise` fires unconditionally — every call "fails" while the log blames the thing the helper was supposed to do. Symptom shape: a naive retry loop, a directory-create helper, or an upload wrapper that "cannot create" / "cannot connect" on a path that plainly exists.

When a workflow contains the same helper twice, diff the two copies before theorising: the copy with `return True` / `return False` is the correct one; the copy missing them is the bug. Fix by making the broken copy match the good one, and wrap the `mkd`/`mkdir` + `cwd` pair in its own `try` so an "already exists" response falls through to `cwd` instead of aborting the step.

## 4. Verify a "fixed" claim by running it, not by reading the closing comment

Before closing an issue that claims a fix landed, reproduce the assertion against current `origin/main` in a throwaway worktree. Never `git reset --hard` or `git checkout` the shared checkout — peers keep uncommitted work and uncontended local commits there.

```bash
GIT="C:/Program Files/Git/cmd/git.exe"; REPO="C:/Users/zerou/findtorontoevents_repo"
"$GIT" -C "$REPO" fetch origin main
"$GIT" -C "$REPO" worktree add --detach "$SCRATCH/verify-main" origin/main
# ... run the tests there ...
"$GIT" -C "$REPO" worktree remove --force "$SCRATCH/verify-main"; "$GIT" -C "$REPO" worktree prune
```

Pin the exact head you tested in the issue comment (`origin/main` = `<sha>`, plus the timestamp) — a claim without a commit is not evidence.

**Distinguish a collection error from a test failure.** On this host `pytest` dies at collection with `argparse.ArgumentError: argument --browser: conflicting option string` (a browser plugin registered twice), which prints like a suite failure. Re-run with `-p no:playwright` (keep `-p no:cacheprovider`) and it passes. If a run reports an argparse/plugin conflict rather than assertion output, the suite never executed.

**Python invocation on this host:** absolute interpreter path, and pop `PYTHONPATH` / `PYTHONHOME` from the env or the process exits with a DLL/`0xc0000142` failure. Prepend the interpreter's own directory to `PATH`.

## Running a repo tool against `main` without cloning the whole history

When the proof is "what does the repo's own checker say about current `main`" (a quality baseline, a rule
registry, an index builder), a full clone of a 300k+-commit repo is the wrong tool. Fetch only the trees the
tool reads:

```bash
"$GIT" clone --depth 1 --filter=blob:none --sparse https://github.com/O/R.git "$SCRATCH/repo"
"$GIT" -C "$SCRATCH/repo" sparse-checkout set .github/workflows tools GHACTIONS_LIVE
```

That lands in seconds and gives the checker every file it parses. Run it with the absolute interpreter and a
popped `PYTHONPATH`/`PYTHONHOME`, and pass `--workflows-dir`/`--out`/`--baseline` explicitly so nothing is
written back into a tree you only meant to read.

**Regenerate a baseline rather than assuming it is a stub.** A baseline file of a few dozen bytes
(`{"schema": "…", "keys": []}`) looks like a placeholder that would let everything through, but it may be
exactly correct — `keys` lists only *blocking* findings. Decide by regenerating:

```bash
python tools/<checker>.py --write-baseline GHACTIONS_LIVE/<baseline>.json   # prints the key count
python tools/<checker>.py --check --baseline GHACTIONS_LIVE/<baseline>.json # must print 0 NEW
```

If the regenerated key set equals the committed one, the gate is live and honest and the "advisory mode"
reading was wrong; if it differs, the committed baseline is stale and is the finding. Either way quote the two
numbers (`N keys regenerated`, `0 NEW of N`) — never the file size.

## 5. Triaging a PR that claims a performance win

For a `fetch-depth` / checkout-depth reduction, verify the premise rather than trusting the PR body: grep the target workflows for history-consuming commands —

```
git log | git diff | merge-base | git tag | git blame | git describe | rev-list
```

Zero matches across all edited files means `fetch-depth: 0` was pure waste (a full-history checkout of this repo is multi-GB), and the PR is sound. Also check that the reduced depth still covers any bounded history the job does read (e.g. a secret scanner walking "last N commits" needs depth > N).

For a mega-PR (thousands of added lines, ~100 files mixing docs, scratch scripts, outbox artifacts and logic), the review verdict is "split it", not a line-by-line read: name the 2-3 focused PRs it should become and ask whether scratch/artifact directories belong in the repo at all.

## 6. Lint locally with the same actionlint the CI installs

A structural error (`property "x" is not defined in object type`, duplicate keys, bad expression syntax) is worth catching before the push. Get the exact version the workflow pins, not whatever is newest:

```bash
VER=$(gh api repos/O/R/contents/.github/workflows/workflow-lint.yml --jq .content | base64 -d | grep -o 'actionlint[^ ]*[0-9]\+\.[0-9]\+\.[0-9]\+' | head -1)
curl -sL -o "$SCRATCH/al.zip" "https://github.com/rhysd/actionlint/releases/download/v$VER/actionlint_${VER}_windows_amd64.zip"
unzip -o "$SCRATCH/al.zip" -d "$SCRATCH/al"
"$SCRATCH/al/actionlint.exe" -no-color -shellcheck= path/to/workflow.yml
```

- `-shellcheck=` disables shellcheck so you do not need it installed; the structural checks are what fail CI here.
- No Go toolchain and no need to know the version: `gh release download --repo rhysd/actionlint --pattern '*windows_amd64.zip' --dir "$SCRATCH" --clobber` then unzip. Use the pinned-version recipe above only when CI pins one.
- **Invoke per file, with a per-file timeout.** A whole-directory `actionlint .github/workflows` can hang for minutes (it resolves remote reusable workflows) and blow the cell limit, losing kernel state mid-audit without naming the slow file. Loop the files with `timeout=20-45s` each and record which ones timed out rather than retrying the directory.
- Run it on the patched file **and** on the pre-patch copy and require rc 1 → rc 0 — a clean run on both means your test never exercised the defect.
- Run it from a directory with no `.github/actionlint.yaml`, or that config changes the rule set and the result no longer matches CI.
- A lint failure on a *branch* while `main` is green usually means the branch was cut from a stale local `origin/main` (it is flagging a file a peer already fixed), not that your edit broke the lint. Confirm `git show origin/main:<file>` before chasing it.
