# Dependabot triage (repo with no auto-PRs)

Use when asked to fix/triage Dependabot alerts.

## When to Use

Trigger: user asks to address/fix Dependabot alerts, review dependency security, or clear critical vulns on a repo — especially when dependabot opens no PRs of its own.

## Read the alert set

```bash
gh api --paginate "repos/{owner}/{repo}/dependabot/alerts?state=open&per_page=100"
```

- `gh api --paginate` emits each page as its OWN JSON document (array). Accumulate across stdout lines — do not parse stdout as a single array.
- Field paths: `dependency.package.ecosystem` / `.name`, `dependency.manifest_path`, `dependency.scope`, `security_vulnerability.vulnerable_version_range`, `security_vulnerability.first_patched_version.identifier` (null when unfixed), `security_advisory.severity`, `security_advisory.cve_id`.
- Tally severities with `collections.Counter`; list criticals (package, manifest, affected range, patched version).
- Alert state lags merges by minutes — verify a fix against the manifest at HEAD (`gh api repos/{o}/{r}/contents/<path>?ref=<branch>` then base64-decode), never against the alert API immediately after merging.

## Repo-specific gotchas

- Search for ALL manifests that reference the package (fresh clone grep, or `gh api --paginate "search/code?q=repo:{o}/{r}+{pkg}"`) — duplicate requirement copies must be bumped together.
- When dependabot opens no PRs (`gh pr list --author app/dependabot` empty), do manual fixes: branch → edit pins → push → PR.
- Prefer patch/minor bumps within the same major. Leave alerts with no upstream patched version open and say so — do not invent a pin that does not exist.

## Version-update job errors (Dependabot Updates red, not alert triage)

When the **Dependabot Updates** job reports `Dependabot encountered an error performing the update`, the per-update error detail (`network/updates/<id>`) is an ephemeral logged-in web-UI artifact — it returns HTTP 404 via the API even with write scopes, and the job id is not queryable after the run. Do not fabricate a failing manifest/package when you cannot read the log.

Verify everything observable instead, in order:

1. **Config targets exist** — read `.github/dependabot.yml` at HEAD; every `directory` it declares must map to a real manifest in the dependency graph (`gh api graphql -F query=@<file>` with `dependencyGraphManifests`). A config that references a directory with no manifest is a real cause.
2. **The SHA-pin comment invariant** — for `github-actions` ecosystem, Dependabot can only move a SHA-pinned action when the pin carries a trailing `# vX.Y.Z` comment naming the release. Scan all workflows on the default branch with `git ls-tree -r --name-only origin/main .github/workflows/` + `git show origin/main:<file>`; every `uses: <owner>/<repo>@<40hex>` must be followed by `# v...`. A bare sha pin (no comment) makes the updater error on that assembly.
3. **Open/closed PR evidence** — `gh pr list --state open --author app/dependabot` should all be mergeable with green checks; a cascade of auto-closed (closed-unmerged, recent) dependabot PRs points to the failing update series.
4. If all four invariants hold and the log is unreadable, the honest move is to record what was verified, note the UI-log access blocker, and ask the maintainer for the error string (block the card `needs_input`) rather than guessing which package failed.

## Fixing

1. Branch off main; edit every copy of each affected manifest (patch-level bump).
2. Commit ONLY intended files — exclude unrelated worktree noise (case-duplicate skill paths, autocrlf churn) by explicit `git add <paths>`.
3. Push, open PR, wait for guard checks (Gitleaks, grep-DB-passwords, scan, runs-for-real, guard), merge squash when green.
4. Verify at HEAD via the contents API (base64 decode), then confirm the CI run on main passes.
