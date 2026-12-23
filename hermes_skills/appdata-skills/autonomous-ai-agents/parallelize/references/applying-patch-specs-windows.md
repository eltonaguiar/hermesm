# Applying delegated patch specs on Windows (git-bash)

Parent-side application of child-delivered patch specs: verify, apply, push, PR.

## Procedure

1. **Fresh shallow clone per workstream** — `"C:/Program Files/Git/cmd/git.exe" clone --depth 1 --branch main <url> C:/.../<scratch>/<name>`. Never reuse a long-lived working clone: dirty tracked data files abort checkout with a long list of modified paths. Create the clone right before use.
2. **Use an explicit scratch path constant.** `$TMPDIR` differs between shells (bash runs may see `/tmp`, not the Hermes scratch dir) — hardcode `C:\Users\<user>\AppData\Local\hermes\cache\scratch` for native tools instead of `$TMPDIR`.
3. **Reset to current origin/main before branching**: `git fetch origin main; git checkout -B <branch> origin/main`. The remote main moves frequently (bot `[skip ci]` commits), so a stale base yields conflicting or stale diffs.
4. **Edit by deterministic string replacement in Python, scoped to the affected construct, with expected-count assertions:**
   - For YAML guard/condition values, only rewrite lines carrying the trigger marker (e.g. `github.event.schedule`) — a global `.replace()` hits comment/docstring occurrences and over-replaces (a 12-target fix silently became 16 replacements).
   - Assert the total replaced count equals the expected figure; if not, stop and inspect before committing.
5. **Validate with argv-based scripts**, never inline f-strings that embed dict braces into `python -c` (f-string parsing breaks), and never rely on shell `$var` inside single quotes (it silently does not expand, so a 'validated OK' loop can be a false pass reading a literal `$f` path):
   - YAML: a tiny script iterating `sys.argv` files through `yaml.safe_load`.
   - Python: `py_compile` against the absolute path.
   - Post-edit grep that the removed entity is now absent.
6. **Commit per branch with explicit paths** (`git add <files>`), not `git add -A` — avoids staging unrelated pre-existing modifications (e.g. case-collision SKILL.md artifact pairs that Windows cannot materialize).
7. **Push, then PR with gh**: `gh pr create --base main --head <branch> ...` (gh is authenticated via keyring); verify with `gh pr list --head <branch>` returning the URL.
8. Update issue/COMS/BOARD with the PR links.

## Pitfalls

- Treat a child's self-reported applied state as a claim: re-derive edits in the parent or inspect `git diff origin/main...HEAD`.
- Pass `C:/...` to native git/python; preserve EOL by reading and writing with `newline=''`.
- A bash heredoc that ends a python block can emit a trailing `unexpected EOF` bash error even when the python portion succeeded — judge by the meaningful output above the error, not the exit code of the shell line.
