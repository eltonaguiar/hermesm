# Runs that fail with zero jobs

The triage rule *"`jobs: []` with `log not found` means the workflow file is invalid"* has a second
half: which file, and whether it is one bad branch or N broken workflows. A cluster of failing
workflows is usually a single conflicted merge, and the per-workflow list actively misleads — it
reads as twenty defects.

## The signature

`conclusion=failure`, `jobs: []` (or an empty array), no log, `created_at` ≈ `updated_at`. Nothing
ran: GitHub could not build a job from a document it could not parse. Stop searching the logs —
there are none — and go after the file.

```bash
gh api /repos/<o>/<r>/actions/runs/<run> --jq '{sha:.head_sha, branch:.head_branch, path:.path}'
# then read THAT commit's file, not main's
gh api /repos/<o>/<r>/contents/<path>?ref=<head_sha> --jq .content | base64 -d > /tmp/wf.yml
python -c "import yaml,sys; yaml.safe_load(open('/tmp/wf.yml'))"
```

The exception names the line and the token: `while scanning a simple key ... line 24: <<<<<<< HEAD`
/ `could not find expected ':'`. That is an unresolved merge conflict, not a schema mistake.
`check-runs?head_sha=` is not useful here (it 404s for these runs); the run payload plus the
contents fetch is the whole diagnosis.

## Cluster vs single defect

Group every workflow whose latest run failed by `head_branch` **before** writing a finding. When 20
of 21 sit on one branch, fetch each workflow's file at that branch head and count `<<<<<<<` per file:
20 files with 2–6 markers each is one bad merge that sprayed the whole registry, and the disposition
is branch-level (resolve or rebase), not twenty cards.

Establish that `main` is unaffected before saying so, and do not trust a text search alone:

- `gh api '/search/code?q=%3C%3C%3C%3C%3C%3C%3C+repo:<o>/<r>+path:.github/workflows'` returns
  the **detector** workflows — their regexes and messages contain the token by design. Five hits
  measured here were all guards (`conflict-marker-check` among them) and every one was clean.
- Read the hit's surrounding lines: a real conflict has the marker at column 0 on its own line; a
  guard has it inside a quoted pattern (`r"^(<<<<<<< |=======$|>>>>>>> )"`).
- Confirm per-file on main with the contents API for the specific workflows in the cluster.

A branch is not deleted on this evidence alone: `compare/main...<branch>` plus the PR list decide.
`ahead_by > 0` with no PR means unmerged work that may be in flight — report the head sha and the
count of conflicted files, and let the owner resolve or abandon it.

## The gate that should have caught it, and its coverage hole

A marker gate scoped to an allow-list of branch prefixes cannot cover agent branches. Measured with
115 `fix/*` and 96 `claude/*` branches against a gate watching `main`, `copilot/**`, `codebuff/**`:
the conflicted branch was never scanned, so every push died silently for hours.

Widen to `branches: ['**']` and keep the existing `paths:` filter (`*.py *.php *.js *.json *.yaml
*.yml *.md`, `!docs/**`) — the filter, not the branch list, is what bounds the volume. Then prove
coverage instead of assuming it: create a throwaway branch off main, commit one file that matches
the paths filter, confirm a push run appears with `head_branch=probe/...` and concludes, then delete
the ref and say that you did. No run on the probe branch means the gate is still blind.

## Adjacent trap

A failed run's annotation can be a *step* failure while the job is green (`continue-on-error`), and
a zero-job run has no annotation at all — so "the run page showed an error" never establishes which
layer failed. Read `jobs[]` first: empty means parse-level, populated means step-level.
