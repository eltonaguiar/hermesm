# Included-minutes exhaustion (billing cap)

A whole private-repo fleet going red at once — every job failing in ~3s, `steps=0`,
an empty log archive (PK zip header, ~22 bytes), no annotations — is GitHub refusing to
schedule jobs, not N workflow bugs. Confirm by comparing the SAME minute on a public
repo: public-repo standard-runner minutes are free and unlimited; private repos draw
from the included pool (e.g. 3000 on paid plans), so public runs succeeding while private
ones fail instantly is the signature. Runs completing normally hours before the block,
with zero success afterwards, date the cutover.

A broken workflow at least starts and logs; a blocked one never does. Check `event`,
the `created_at`→`updated_at` gap, and the job's `steps` count before debugging YAML.
The billing REST endpoints moved (410) and the budgets endpoints are Enterprise-Cloud-only
(404 for individual accounts) — usage cannot be read via API reliably, so verify behaviorally.

## Enumerating the account's repos

`gh api users/{login}/repos` omits private repos — use `user/repos?affiliation=owner`
to see them (measured: 87 shown vs 100 owned incl. 22 private). A "no private repos"
conclusion drawn from the former is wrong.

## Bulk-disable all workflows on a private burn repo

- Paginate the workflow list — `/actions/workflows` caps at 100/page; a single page
  disables only the first 100 of e.g. 198 and leaves the rest active.
- `PUT /repos/{o}/{r}/actions/workflows/{id}/disable` per id; a 403
  "Unable to disable a workflow that is not active" is the already-disabled case, not an error.
- Re-count states across ALL pages to verify `active: 0`.
- GitHub-managed workflows (`dynamic/dependabot/update-graph`, Dependency Graph) cannot
  be disabled (422) and do not consume runner minutes — leave them.
