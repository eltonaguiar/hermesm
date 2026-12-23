# Dependabot runs: query with `event=dynamic`, judge by the job definition

Dependabot runs do not appear under `/actions/workflows` and are not found by a `branch=main` run
sweep — the repo is usually too high-volume for them to land in the newest 100. Query them with
`gh api "repos/$R/actions/runs?event=dynamic&per_page=100&page=N"` and filter
`path == "dynamic/dependabot/dependabot-updates"` (the API's `total_count` ignores the event filter,
so paginate and count yourself). Runs sort newest-first across pages; collect by run id to dedupe.

Root-cause a long Dependabot red streak from the job log, not from PR comments: fetch
`/actions/runs/<id>/jobs`, then `/actions/jobs/<job_id>/logs`, and read the `Job definition:` JSON
line. A failing job with `"command":"recreate"`, `"package-manager":"github_actions"` and
`"dependencies":[]` ends in `Dependabot::NotImplemented` (updater.rb:47). That is an updater gap,
not code and not an agent.

Discriminate by sampling successes too: a recreate with a non-empty `dependencies` list
(e.g. `["actions/setup-node"]`) can succeed, so "recreate always fails" is wrong. The recorded
fix is: stop commenting `@dependabot recreate` on ecosystem-wide jobs, close the stale
github-actions PRs, let the weekly schedule reopen single-dependency PRs, and bump the remaining
SHA pins by hand.

Also check the repo labels named in `dependabot.yml`: if `dependencies` / `github-actions` /
`python` do not exist, every new PR carries a "labels could not be found" comment. That is a
separate config defect from the recreate loop — report both, do not merge them into one cause.

Host quirk: bare `gh` on this box resolves to the Hermes app-payload copy and fails
`Access is denied`; call `C:\Program Files\GitHub CLI\gh.exe` explicitly (or set `GH_BIN`) from
Python subprocesses.
