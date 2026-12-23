# Validated patch fan-out — external repo issue -> proven `.patch` per issue

Use when the work is fixing open issues in a repo you are a contributor to (or any checkout you must not
dirty) and the deliverable is a patch/PR, not a local commit.

## Shape of the batch

1. **Round 1 — diagnosis only, one child per issue.** Each brief carries the repo path, the issue number/title/
   verbatim body, and a read-only constraint (do not edit, do not commit, do not push, no `cargo build/test`).
   Ask for: root cause with file:line, exact symbols, proposed minimal patch (diff), test plan, edge cases.
   Read-only children are cheap and safe to run in parallel.
2. **Round 2 — implement + validate in a SCRATCH COPY, one child per issue.** Feed each child the round-1
   diagnosis verbatim as context so it does not re-derive it.

## Rules that made the patches usable

- **The real clone is read-only.** The child copies the checkout to
  `...\cache\scratch\<repo>_fix_<issue>\` (including `.git`) and runs everything there with
  `cargo test --offline -p <crate> --target-dir .target`. Require `git status --short` in the real repo to be
  empty in the child's report, and re-check it yourself afterwards.
- **One patch file per issue:** `...\cache\scratch\<repo>_fix\<issue>.patch`, generated with `git diff` in the
  scratch copy (exclude `.target/`).
- **Untracked new files are NOT in `git diff`.** Repo conventions often require a doc (`updates/<date>-<slug>.md`,
  CHANGELOG). Run `git add -N <newfile>` in the scratch copy before diffing so the doc is a file-creation hunk
  inside the patch (fix + doc land together).
- **Line endings: read `git config core.autocrlf` before hand-converting.** On a repo with
  `core.autocrlf=true` (the WinRust clone has it) git stores LF in the index and the emitted diff is
  LF-only even when the working files are CRLF, and `git apply --check` still passes against the CRLF
  checkout. When `autocrlf` is unset, match the tracked file's endings yourself (check `.gitattributes`
  first — many repos have no blanket rule). Either way, capture the diff in BINARY mode
  (`subprocess.run([git, '-C', sc, 'diff', '--', paths], capture_output=True).stdout`, then
  `open(out, 'wb').write(data)`); a Python text-mode read/write silently rewrites CRLF to LF and can
  corrupt a patch built for a non-normalised repo.
- **Read the patch hunks yourself before calling it ready.** A child can pass its own tests and still ship
  a broken patch: a removed call with no replacement (one #1267 child deleted `SetProcessDPIAware()` and added
  no DPI-awareness call at all), an unused binding that trips `clippy -D warnings`, a `wParam` decoded
  without its LOWORD mask, or a doc left outside the diff. Check: every removed call is replaced, every new
  symbol is used, constants match the API contract, and the required doc is a file-creation hunk inside the
  patch.
- **Two child rounds is the budget for mechanics: finish small semantic gaps in the parent.** If a round-2
  patch still misses a requirement (a removed call not replaced, a wrong bit mask, the doc not in the diff),
  edit the scratch copy yourself, re-run the crate's tests and clippy, regenerate the patch with binary-mode
  `git diff`, and re-verify `git apply --check` — instead of a third `continue` round. A continue round costs
  tens of minutes and can drop the same requirement again; the parent's fix takes a few minutes and is directly
  verified. Keep the child's copy as the scratch; never touch the real clone. If a child's report omits clippy,
  run it yourself before calling the patch ready — silence is not a pass.
- **Verify the agreed output path, not the one in the report.** Children drift to
  `%USERPROFILE%\<issue>.patch` and `%USERPROFILE%\updates\...` instead of the scratch path you named.
  When the agreed path is missing, search scratch + the home dir, move the stray files into the scratch
  dir, and decide yourself whether the content is acceptable (or finish it in the parent) before
  re-dispatching.
- **Vary the model option across children to learn route reliability.** A batch pinned to different options
  tells you which routes answer (observed reliable: `fr-auto`, `pool-nvidia`, `KILO`; observed failures:
  `fr-q37` / `pool-apertis` / `fr-luna` hit freellmapi HTTP 429, `pool-agnes` hit HTTP 400 "model cannot
  be served"). On a route failure, probe the route (see the `freellmapi` skill) and re-dispatch the SAME
  brief on a route that answers; do not change the brief.
- **`git apply --check <patch>` against the clean real repo, done by the parent too.** rc 0 proves the patch
  matches the actual tree; never trust the child's word for it.
- **Prove the code with the repo's own tests in the scratch copy**, and establish the BASELINE for known-failing
  tests cheaply: `git stash` the change in the same scratch copy, re-run only the named failing tests (reuses
  the warm `.target`), then pop. Report: passed / failed / ignored counts, failure names, and clippy (plain and
  `-D warnings`) with attribution of pre-existing lints vs new code.
- **Reuse a warm `.target`.** A failed attempt leaves a compiled scratch copy; when re-dispatching the same
  issue to another model, point it at that copy (`git checkout -- <stray paths>` first, never the real repo) so
  the build is incremental instead of 15+ minutes cold.
- **Protected agent-instruction files (`AGENTS.md`) can be unwritable for a child.** If the guard blocks
  the write, put the proposed row text in the doc's Follow-ups section and ship the patch without that file;
  do not retry the blocked write.
- **Tell children to keep replies short.** Pasted files or full build logs kill a child with `Response remained
  truncated after 4 continuation attempts` and lose the whole run; counts and paths are enough.
- **Give an explicit decision policy** ("make all remaining decisions yourself, do not ask; report assumptions")
  or the child stops at each choice (scope, placement, baseline, line endings) on separate `continue` rounds.

## Re-verify against the CURRENT upstream before calling a patch ready

A patch validated against the commit you cloned can be obsolete or unappliable a day later: upstream repos move
fast, and the local checkout may sit on a branch that is not even an ancestor of `origin/main`.

1. **Fetch and compare first.** `git -C <clone> fetch origin && git -C <clone> log -1 origin/main --format='%h %s'`,
   then `git -C <clone> merge-base --is-ancestor <local-base> origin/main` (can answer NO — a feature branch is based
   on an older main), `git -C <clone> rev-list --count <local-base>..origin/main`, and
   `git -C <clone> diff --stat <local-base> origin/main -- <files the patch touches>`. Any file that moved upstream
   is where a conflict or a silent semantic regression will land.
2. **Check whether the issue is already fixed upstream.** `gh issue view <n> --repo <o/r> --json state,comments`
   and `gh pr list --repo <o/r> --state all --limit 30 --json number,title,state,headRefName`. A maintainer may have
   closed it with "fixed on main by <sha>" or an open PR may implement the same fix: DROP the patch instead of
   submitting a duplicate. Also check whether merged PRs cover only part of the issue (e.g. a local/UI search
   fix that leaves the other search path — the hotkey launcher — untouched).
3. **Validate on a detached worktree of `origin/main`,** never in the real clone:
   `git -C <clone> worktree add --detach <scratch>/main_wt origin/main`, then `git apply --check` every patch
   there and re-run the crate tests + clippy with the warm `--target-dir`. Clean it up after:
   `git -C <clone> worktree remove --force <scratch>/main_wt` (on Windows this can report `Permission denied`
   even though the registration is gone; finish with `shutil.rmtree` and `git worktree prune`, and confirm
   `git worktree list` is back to its original count).
4. **If the patch conflicts, rebase it in the parent:** `git apply --include=<path>` for the parts that still apply,
   port the remaining hunks by hand in the worktree (match the upstream refactor, e.g. a function split into a
   wrapper + `query_page`), re-run tests/clippy, regenerate the patch with binary-mode `git diff`.
5. **Check it against in-flight PRs too:** `git -C <clone> fetch origin pull/<n>/head:pr<n>`, check out that ref
   in the worktree and `git apply --check` again. A patch that still applies after an open PR merges is a much
   stronger submission.
6. **Take the exit code from the program, not the pipe.** `git apply --check x.patch | head; echo $?` prints
   `head`'s status, so a failed apply reads as rc=0. Use `subprocess.run(...).returncode` or `${PIPESTATUS[0]}`.
7. **`git diff` omits untracked new files.** For a code-only patch with new source files, `git add -N <new files>`
   before diffing, or the patch silently loses them (observed: a code-only diff showed 2 of 4 files until the two
   new modules were added with `git add -N`).

### Target-repo conventions to check before including docs or running tests

- **Do not assume the home repo's conventions.** Check `git ls-tree --name-only origin/main` for the directory a
doc convention assumes: the `updates/YYYY-MM-DD-*.md` habit is Hermes's, not WinRust's — WinRust has no `updates/`
dir, so an upstream WinRust patch should be code-only. Read the target repo's `AGENTS.md`.
- **Separate Cargo projects:** in WinRust, `plugins/rust-search` is NOT a workspace member and its package is named
`rs`, so `cargo test -p rs` from the root fails (`package ID specification did not match any packages`). Run
`cargo test --offline` inside `plugins/rust-search` with its own `--target-dir`.
- **`plugin-launcher`'s `build.rs` asserts every `payload.txt` entry exists under `payload/`** (panic:
`payload\rs.exe is missing: run scripts\build-all.ps1`). To run its tests in a scratch worktree, create stub files
(`MZ stub`) named for each non-comment line of `payload.txt` under `payload/`.
- **`cargo clippy --all-targets -- -D warnings` can exit 0 while the build script prints `unknown lint` warnings**
(`clippy::manual_checked_ops`, `clippy::chunks_exact_to_as_chunks`) — attribute those as pre-existing toolchain
noise, not as new warnings in the patch's files.

## Verification checklist before reporting a patch as ready

- [ ] upstream checked at act time: `git fetch origin`, issue state + open PRs (drop the patch if already fixed)
- [ ] `git apply --check` rc 0 on a clean worktree of CURRENT `origin/main` (not only the branch you cloned)
- [ ] `git apply --check` rc 0 on the clean real repo (parent re-run)
- [ ] real repo `git status --short` empty
- [ ] patch contains every source file + the required doc (doc added with `git add -N` before diffing)
- [ ] every removed call is replaced; no unused bindings, no wrong bit masks, no missing awareness/scaling calls
- [ ] patch written in binary mode and re-checked with `git apply --check` after the final regeneration
- [ ] tests: `X passed / Y failed / Z ignored`, failures named and shown to be pre-existing
- [ ] clippy result attributed to old vs new code (no new warning in the changed files); a report that never
      mentions clippy means clippy was not run
