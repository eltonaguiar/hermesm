# Step conditional semantics and retry ladders

Depth for workflows whose retry/fallback steps run when they should not, or fail to run when they should.

## A step whose `if:` names no status function cannot rescue a failed job

Once an earlier step in the job fails (without `continue-on-error`), the job state is failure, and a step
whose `if:` contains only data expressions is **not scheduled** - even when the expression is literally true.

The trap looks like this:

```yaml
- name: Deploy (attempt 2)
  id: try2
  run: ...                      # fails
- name: Pause before attempt 3
  if: steps.try2.outcome == 'failure'   # true - and still skipped
```

`steps.try2.outcome` really is `failure`; the step still does not run. Adding the status function makes the
intent explicit and reachable:

```yaml
  if: failure() && steps.try2.outcome == 'failure'
```

Use `always()` instead of `failure()` when the step must run after success as well. If a step exists to handle a
failure, its condition must contain a status function - no exceptions.

**Verification rule:** a ladder fix is proven by the previously-skipped step appearing in the step list *with a
conclusion of its own*, never by the job's overall conclusion. Job-level green/red says nothing about whether the
branch was entered.

## Read `outcome`, not `conclusion`, on a `continue-on-error` step

A step with `continue-on-error: true` reports `conclusion: success` while `outcome: failure` when it actually
failed. Reading the conclusion of a masked attempt produces the wrong diagnosis every time - "the first deploy
succeeded, so the retry fired for no reason" - when the truth is the opposite: the first attempt failed, the
mask fired the pause, and the retry is doing its job.

Diagnostic tell: the step *after* the masked one ran. A pause/fallback that only fires on failure executing is
evidence that `outcome` was failure, regardless of what the conclusion column says.

## Prove the retried operation can succeed before adding a retry

Ask what a successful retry would change. If the failing step targets the **same host, account, protocol and
remote directory** as a step immediately above it that just succeeded, the answer is nothing: the ladder
re-uploads identical bytes, costs the sum of its sleeps on every run, and reddens the job.

Check the destination before believing the retry is a recovery mechanism:

```
grep -n 'server-dir\|server:\|local-dir' <workflow>.yml
```

A deploy step whose `server-dir` duplicates the preceding step's is a copy-paste duplicate, whatever its name
says. Deleting it (or repointing it at the directory the name promises) removes a guaranteed-failing step and
its delays at once.

## Separate credential, host and path with a matrix probe

When a login fails, do not assume the secret is dead and do not assume the host is locked out. One probe
workflow that tries **every** credential set against **every** known host, printing one row per pair, settles it
in a single run:

```
NAME (ENV VAR NAMES ONLY)   OK|FAIL  reason   ip=<resolved ip>
MAIN   ...                  OK    login works  ip=...
OTHER  ...                  OK    login works  ip=...      # same ip => host is up, account is fine
```

Interpretation:

- Same credential set OK here, FAIL in the deploy workflow => the pairing of account + protocol + destination is
  the problem, not the secret.
- Two different accounts OK against the same IP => not a host lockout, whatever the timing suggests.
- Include the credential *shape* (user length, pass length, leading/trailing whitespace, case, presence of `@`)
  so a truncated or padded secret is visible without printing the secret.

Never print secret values; compare lengths and shapes only.

## Backoff must exceed the measured lockout

N failures spaced T apart prove the window is longer than `(N-1) * T`. If three attempts 300 s apart all fail
identically, the lockout - or the underlying defect - outlasts 600 s, and lengthening the sleep is decoration
rather than a fix. Measure, then either exceed the measured window substantially or stop retrying inside the run
and let the next scheduled run carry the retry.

Count sleeps as cost: a ladder that fires on every run adds its total sleep to every failure, and a ladder on a
step that cannot succeed adds it to runs that were already red for an unrelated reason.

## Never let the ladder hide the first failure

`continue-on-error` on attempt 1 is what makes a run's step list show `success` for a step that failed. If the
mask is kept, make the **last** attempt the gating one (no `continue-on-error`) so exhaustion still fails the
job, and emit an annotation on the masked attempt naming what failed. A ladder that ends in a masked step turns a
recurring outage into a green badge.
