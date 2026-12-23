---
name: gha-action-pin-floor
description: Enforce GHA action pin floors across .github/workflows.
version: 1.0.0
author: Hermes Agent
license: MIT
metadata:
  hermes:
    tags: [github-actions, workflow-pin, floor, enforcement, repo-maintenance]
    category: devops
---

# GHA action pin fleet-floor enforcement

## When to Use

Use when a repo's `tests/test_action_pin_baseline.py` enforces `MIN_MAJOR` floors on GitHub Actions pins (e.g. `actions/checkout@v7`, `actions/setup-python@v7`) and you need to bump a workflow's pinned action that sits below the floor. Each floor raise generates a batch of pin bumps across the workflow set — this is a recurring maintenance class, not a one-off fix.

## Procedure

1. **Read the floor table.** Open `tests/test_action_pin_baseline.py` and read `MIN_MAJOR: dict[str, int]`. Only slugs listed there are guarded; a slug absent from the table has no floor. Note each slug's floor major.

2. **Find sub-floor pins, in LOADABLE files only.** Grep `.github/workflows/` — not the whole tree — for
   `uses: <slug>@v<N>` where N < floor. The baseline test globs `*.yml`, so a file named
   `foo.yml.disabled` / `.retired` / `.draft` is **out of scope by design**: it never loads and the test
   never sees it. If your scan reads `WORKFLOWS/<slug>/workflow.yml` out of a corpus, the extension is
   already gone and every residue file will look like a violation — join `meta.json.kind` and report
   `total / active` before calling anything a defect. SHA-pinned third-party actions and branch-name pins
   are out of scope (they cannot be compared to a major number).

3. **Bump each pin.** Edit each `uses:` line to `@v<floor>` (or the current fleet major if it exceeds the floor). Preserve the rest of the line (quoting, path, `with:` block). One workflow can carry multiple guarded slugs — bump every below-floor one; bumping only one leaves a red row.

4. **Run the pin baseline test.** `pytest tests/test_action_pin_baseline.py -q` — all tests must pass, including `test_no_workflow_pins_a_tracked_action_below_its_floor` and `test_floor_tracks_the_highest_major_in_use`. If collection aborts with `argparse.ArgumentError: argument --browser: conflicting option string`, either set `PYTEST_DISABLE_PLUGIN_AUTOLOAD=1` (seleniumbase plugin registers `--browser` twice under Python 3.14) or pass `-p no:seleniumbase` to pytest to disable just that plugin — both work.

5. **Run the repo's workflow pre-commit gate.** It validates every workflow file (yaml_ok, shell_ok, run blocks, trailing-backslash warnings). It must report RESULT: PASS before you commit. A pre-existing broken file elsewhere in the 420-workflow set can block your commit even though you only touched one file.

6. **Commit locally, do NOT push.** Main is storm-committed by bots every few seconds; a push will race and be non-fast-forward. Land via the dispatcher's owning seat, or follow the fetch→rebase→push loop only if explicitly instructed to push.

## Getting a tree you can trust (do this before step 2)

**Never bump pins in a shared working tree.** Those trees carry other agents' uncommitted edits, and
`git add .github/workflows` sweeps them into your commit. Observed: a two-file pin bump became a five-file
commit carrying two unrelated workflows someone else was mid-edit on; it was only caught by reading
`git show --stat HEAD` before opening the PR.

Recipe:

```bash
# blobless sparse clone: ~12 s instead of a 300 s+ full clone of a large monorepo
git clone --depth 1 --filter=blob:none --sparse https://github.com/OWNER/REPO.git <clean-dir>
git -C <clean-dir> sparse-checkout set .github/workflows tests   # add paths as imports demand
```

Then, before committing:

```bash
git -C <clean-dir> add .github/workflows/<file1>.yml .github/workflows/<file2>.yml   # explicit paths only
git -C <clean-dir> show --stat HEAD          # must list ONLY the files you touched
```

**A floor raise *or a newly added workflow with below-floor pins* is a repo-wide red, not a per-file bug.**
Raising `MIN_MAJOR` for a slug, or landing a new `*.yml` that still pins `checkout@v4` / `setup-python@v5` /
`upload-artifact@v4` while the floor is v7/v7/v6, turns every open PR's actionlint red even when those PRs
never touched the file. Land the one pin-bump on `main` first, then `update-branch` the others — do not open
a pin fix on every branch. When a *branch* is red for it, re-run the test against current `main` before
treating the PR diff as the defect.

## Shell hygiene (Windows)

Before spawning Python, hermes, or any CLI subprocess:

- Pop `PYTHONPATH` and `PYTHONHOME` from `os.environ`. Hermes's venv leaks them; Python dies at load with `0xc0000142`.
- Call the interpreter by absolute path: `C:\Users\zerou\AppData\Local\Programs\Python\Python314\python.exe` — bare `python` hits the WindowsApps alias-store stub.
- Call `hermes` by absolute path: `C:\Users\zerou\AppData\Local\hermes\bin\hermes.exe` — the MSYS bash wrapper is broken (syntax error at line 77).
- Use Windows-native paths (`C:/Users/...`), never MSYS `/c/...`, for native tools (python, git, hermes).

## Pitfalls

- **A pin "violation" in a residue file is not a violation.** The guard globs `*.yml`; `.yml.disabled`,
  `.retired` and `.draft` never load. A scan that flattens the filename (or that greps all of
  `.github/workflows/` with `*`) reports dozens of phantom offenders — check the file extension and the
  corpus `kind` field before writing a single edit, and quote the active count, never the total.
- **`done` is not proof of a clean tree.** A prior `done` kanban card may have left sub-floor pins in place. Always re-derive by grepping the workflow set against `MIN_MAJOR`, never trust `kanban show` status.
- **Commit hooks validate all 420 workflows**, not just the one you staged. If any file elsewhere is broken, `yaml_broken: 0` fails and your commit is blocked. Check that line before assuming the gate is green.
- **Floor changes are separate from pin bumps.** Raising a `MIN_MAJOR` floor (e.g. checkout v6→v7) is a different change class from bumping pins to an existing floor. Do not raise a floor in a pin-bump change — a derived floor that self-lowers is a guard failure.
- **CRLF line endings.** Workflow files may use CRLF; edit with byte-level replacement (`data.replace(old, new)` on `rb` read) rather than text tools that can mangle line endings and produce `SyntaxError: invalid decimal literal` or YAML parse failures downstream.

## Standing-backlog gate

After completing a pin bump, re-grep `.github/workflows/` for any remaining sub-floor pins among **loadable**
workflows (`*.yml` only) before declaring the loop dry. One file fixed does not mean the fleet is clean — verify
zero offenders remain.

Do not count or "fix" residue: a `.yml.disabled`/retired/draft file pinning an old major is correct — bumping it is
unverified churn in a file no runner loads, and reporting it inflates the finding by an order of magnitude.

## Reference

- `tests/test_action_pin_baseline.py` — defines `MIN_MAJOR` and the `USES_RE` pin parser; the source of truth for floors.
- Pre-commit hook output `RESULT: PASS` — required before commit.
- Kanban `complete --result "<one line>"` — cite the bumped file(s) and test count (e.g. "9 passed").

