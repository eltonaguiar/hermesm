# Failures that are not code defects

Three classes produce a red (or misleadingly green) run without a bug in the diff. Classify them
before you touch code, because the wrong fix is expensive.

## 1. Zero-job startup failure

Signature: `conclusion=failure`, `gh run view <id> --json jobs` returns `jobs: []`, and
`gh run view <id> --log-failed` returns **0 lines**. There is no failed step because no job ever started.

- These arrive in waves — a push that touches many workflow files can produce dozens at the same minute.
  Counting them as "N failures" overstates the estate; they collapse to one event.
- Classify as `UPSTREAM`/transient, not a defect. The only action is to confirm the workflow still fires on
  its next schedule.
- Their tell in a table: a `failure` row with no failing step and no log. Never write a defect note for these.

Contrast with a real masked failure: run is `success` but the log carries a timestamped `##[error]`/traceback
from a step that actually ran. That one is a defect.

## 2. Auth that fails only inside CI (530 FTP, 1045 MySQL, 401 API)

Signature: the same credential works from a normal shell or a self-hosted box but the hosted runner gets
`530 Login authentication failed`, `1045 Access denied`, or `401`. Hosting grants are frequently **scoped to an
IP**, and hosted runners rotate egress IPs on every run.

Diagnosis order — never rotate first:

1. Run a read-only credential-matrix probe from a machine with a **stable IP** (a self-hosted runner or the
   owner's host) that prints only `ok`/`fail` per (host, user, pass) pair, never the values.
2. If every pair authenticates from the stable IP, the secret is fine and the fault is the runner IP.
3. Fix by moving the job to the stable-IP pool (`runs-on: [self-hosted, <label>]`), not by rotating.
4. Only rotate when the probe itself fails.

Rotating a working secret breaks a live deploy and hides the real cause; it also burns the one clean signal
you had.

## 3. `*.yml.disabled` does not disable anything

Renaming a workflow file to `<name>.yml.disabled` leaves the original `<name>.yml` in place unless it was
*renamed out*, and GitHub keeps running the live file. Seen in practice: a workflow marked "retired by design"
still holding a schedule and producing runs, with a `.disabled` twin sitting beside it.

- The control that actually disables is `gh workflow disable <file> --repo OWNER/REPO` (and `enable` to undo).
- Verify with `gh workflow list --json path,state` and read `disabled_manually`, not with the filename.
- When auditing, enumerate states, not names: a `.disabled` twin existing is evidence of an *attempt*, never of
the effect.

## Related: repo secrets are write-only

`gh api repos/O/R/actions/secrets` lists names and `updated_at` only — you cannot read a value back. So
"confirm the secret landed" means "the job that consumes it ran and succeeded", not "updated_at changed".
`gh secret set NAME --repo O/R` reading the value from **stdin** keeps it out of argv and shell history.
