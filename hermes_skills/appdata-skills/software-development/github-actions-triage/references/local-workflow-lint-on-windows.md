# Verifying a workflow edit locally on the Windows host

Before pushing a `.github/workflows/**` change, reproduce the gates locally — the repo's own
`workflow-lint.yml` gate fails on things a plain YAML parse misses.

## actionlint

- **Always pass `-shellcheck=`.** actionlint's shellcheck integration hangs forever on this host
  (the binary parses the file in ~1 ms, then blocks). `shellcheck` itself works when invoked
  directly, so lint the few changed script bodies separately. CI runs actionlint with
  `-shellcheck=`, so the local verdict matches.
- **Never pass all ~420 workflow paths in one argv** — Windows `CreateProcess` dies with
  `[WinError 206] filename or extension is too long`. Chunk the file list (40 per call) in Python.
- Run it from the repo/worktree root so it picks up `.github/actionlint.yaml`.

## pytest

The host's site-packages autoloads `seleniumbase`'s pytest plugin, which raises
`argument --browser: conflicting option string` and aborts with rc=3 before collection. Run with
`PYTEST_DISABLE_PLUGIN_AUTOLOAD=1` in the env.

## Gates that fire only when you touch workflow files

- `tests/test_workflow_lint_gate.py` asserts the per-file `queue` exemption set in
  `.github/actionlint.yaml` **equals** the set of workflows that use `concurrency.queue`. Removing
  `queue:` from a workflow without also dropping its entry is a red CI run ("queue exemption set
  equals the queue users"). Same file also enforces the silent-`continue-on-error` ratchet
  (`tools/silent_continue_on_error.py --verify --baseline docs/silent_continue_on_error_baseline.json`)
  and the action-pin floor.
- Removing `continue-on-error: true` never breaks the ratchet (stale baseline entries are only a
  notice, rc stays 0), so a fix branch can stay a clean one-file diff; the prune of the stale keys
  belongs in its own commit/branch.

## Git mechanics on this host

- `git commit -F -` blocks forever (stdin is inherited, not closed). Write the message to a file in
  `$TMPDIR` and use `git commit -F <file>`.
- `git push --force-with-lease` fails with `(stale info)` when the remote-tracking ref was never
  created by an explicit-refspec fetch. Pass the expected SHA explicitly:
  `git push --force-with-lease=refs/heads/<branch>:<old-sha> origin HEAD:<branch>`.
- Rebase a stale fix branch in a scratch worktree (`git worktree add -b ... <dir> <sha>`), not in the
  main checkout — the shared repo usually has another agent's dirty file in it. `git worktree prune`
  clears registrations whose directory was deleted by a prior run.
- `main` moves every few minutes in this repo (auto-commit bots), so re-`fetch` and rebase immediately
  before pushing; `git diff --stat origin/main` is the only honest check that the diff has no
  runtime-data churn.
