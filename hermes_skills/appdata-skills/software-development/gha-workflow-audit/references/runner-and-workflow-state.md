# Workflow state, runner identity, and duration measurement

Three failure classes that look like code defects in a sweep and are not. Check these before filing a finding.

## 1. A `.yml.disabled` rename does NOT disable a workflow

Renaming `.github/workflows/x.yml` to `x.yml.disabled` only removes ONE registration. If a live `x.yml` also exists
(copy left behind, or reintroduced by a later commit), GitHub keeps scheduling it, the Actions API still reports it
`active`, and runs keep appearing in the same page you just declared retired.

- The authoritative control is the API: `gh workflow disable <file> --repo <owner>/<repo>` (and `gh workflow enable`).
- Verify in the workflow list, not the sheet: `gh workflow list --all --json path,state` and require
  `state == "disabled_manually"` for the exact file you touched.
- The same trap applies to sweeps: a `.disabled` sibling in the repo does not mean the workflow is off. Grep the live
  names too (`discord-bot.yml` next to `discord-bot.yml.disabled`) and check `state` for each.
- A sheet row saying `BY_DESIGN / retired` is a claim, not evidence. Cross-check the state field whenever the row also
  shows recent runs.

## 2. Runner IP is a real dependency — `530` / `1045` are often identity, not credentials

A credential that authenticates from one host and fails from another is an **allowlist** problem, not a rotation problem.

Symptoms: FTP `530 Login authentication failed`, MySQL `1045 Access denied`, from GitHub-hosted runners only, while the
same secrets work from a self-hosted box. Shared hosts frequently scope grants per source IP; hosted runners rotate
IPs on every job, a self-hosted runner does not.

- **Prove it before rotating anything.** Run the repo's own credential-matrix probe (or a one-line login test) *from the
target runner*, quoting ok/fail per (host, user, pass) pair without printing values. If every pair logs in from the
stable-IP host, the secrets are fine and rotating them breaks working deploys.
- **Fix = runner pool, not secrets.** Move the specific job: `runs-on: [self-hosted, <label>]`. Keep build/test jobs on
  hosted runners when the self-hosted pool lacks their toolchain.
- The change is one line per job and reviewable in a diff; note that many repos gate this behind an indirection like
  `runs-on: ${{ vars.ACTIONS_RUNNER_LABEL || 'ubuntu-latest' }}`, so replacing the expression with a literal list is a
  deliberate override — say so in the PR body.
- **Verify with the workflow that is cheap to re-run**, and prove the runner: the log header prints `Runner name:`.
  A deploy that previously 530'd going green in ~60 s on the self-hosted runner is the evidence; a green run alone is not.
- Sequencing for a genuine rotation (advance the target before the secret): make the server-side guard accept the new
  value *and* the legacy one, flip the secret, then retire the legacy fallback. Never rotate and deploy in the other order.

## 3. Run duration from `startedAt`→`updatedAt` includes queue and approval wait

A run that sat queued, or waited on an environment approval, reports a duration measured from queue time. The result is
wild values (hundreds of thousands of minutes, i.e. weeks) that poison any mean.

- **Use the median of runs under a sanity cap** (e.g. drop spans > 180 min) for an "average runtime" column, and say the
  method in the note: median of the last N runs under the cap.
- **Prefer job timestamps** when a real number matters: `gh run view <id> --json jobs` gives per-job `started_at` /
  `completed_at`, which exclude queue time.
- A single absurd span in an otherwise normal series is the approval/queue case, not a slow run. Report it as excluded,
  do not silently average it in, and do not let it become a "longest workflow" finding.
- When a column of `n/a` values is being triaged: split the causes rather than filling blanks — no workflow file
  (residue), zero runs (dispatch-only or platform-managed), and unmeasurable (queue/approval skew) are three different
  answers and only one of them is fixable by data.
