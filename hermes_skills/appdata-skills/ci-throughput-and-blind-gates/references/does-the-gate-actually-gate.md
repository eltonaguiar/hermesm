# Does the gate actually gate?

A checklist for CI gates, guards and enforcement steps. Every item below is a way a gate can look present, be trusted in
a review, and enforce nothing. Run the checks in order against any workflow whose *purpose* is to block something.

## 1. A skipped guard is not a passing guard

```yaml
- name: Content guard
  run: check.sh                      # no `if:` -> auto-skipped when any earlier step fails
- name: Deploy
  if: always() && steps.guard.outcome != 'failure'
```

A step with no condition is skipped the moment anything upstream fails — and **a skipped step is not a failure**, so
`outcome != 'failure'` passes and the deploy proceeds. The guard cannot veto in the one case it exists for: a run that
has already gone wrong.

Rules:
- A step that must veto another needs `if: always()` itself, so its outcome is `success` or `failure`, never `skipped`.
- Or the gate needs `== 'success'` instead of `!= 'failure'`. `!= 'failure'` is only safe when the referenced step is
guaranteed to run.
- Keep the `always()` on the action when it is deliberate (publishing despite a failed commit). Fix the guard, not the
deploy.

Evidence shape that proves it: a run whose timeline shows `commit FAILED → guard skipped → deploy started`.

## 2. A `paths:` filter is a claim that the path can change

```yaml
on:
  pull_request:
    paths: ['some/data/file.json']    # but the file is in .gitignore
```

An ignored or untracked path never appears in a diff, so the filter can only match a force-add. Verify before trusting
any `paths:`-scoped gate:

```bash
git check-ignore -v <path>                    # rc 0 = ignored  -> the gate can never fire
git cat-file -e origin/main:<path>            # rc != 0 = not on the default branch at all
git log --oneline -3 origin/main -- <path>    # no commits = nothing generates it
```

A run-less workflow in the inventory is not "quiet" or "one-off" — ask **why** it has no runs. A `paths:` entry for a
file that never changes, or can never be committed, is decoration. Route the check to where the file actually changes
(the producer that writes it), or un-ignore the path; changing the trigger alone cannot help, because CI cannot read an
ignored file either.

## 3. A check that consumes the resource it checks

A token preflight that validates by calling `GET /repos/{repo}` spends one unit of core REST quota — so when the shared
PAT is drained it returns 403, the caller classifies it as "rate limited", and every pushing workflow emits a warning.
The preflight spends the scarce resource to ask whether the scarce resource exists.

- `GET /rate_limit` is documented as **not** counting against the limit. Probe it first and read
  `resources.core.remaining`.
- Probe free → billable; on exhausted, emit a `::notice` (not a warning) and let the work proceed, because the git
  protocol does not draw on REST quota.
- Keep the auth check for the healthy path: a genuinely bad token must still fail fast.

Generalises: before adding a health check, ask what the check itself costs, and whether a cheaper endpoint answers the
same question.

## 4. A comment that describes a control is not the control

Headers lie in the direction of optimism: "Fails the build to stop unvalidated data reaching the dashboard" survives
in a file long after the wiring is gone. Verify with three greps, not by reading the comment:

```bash
grep -l '<workflow-name>\|<the tool>' .github/workflows/*.yml   # any OTHER workflow referencing it?
grep -c '<the artifact>' <the consumer code>                    # does the publisher read the artifact?
grep -n 'needs:\|workflow_run' .github/workflows/<consumer>.yml  # is there a real edge?
```

Zero hits in all three means the gate is a comment: a RED run is advisory in the UI and nothing downstream acts on it.
Correct the comment (so the next reviewer does not trust a control that is not there) and record the two legitimate
remediations — wire it, or drop the cost — as an owner decision rather than silently changing publishing policy.

Also check whether the artifact is even read: a JSON that the step overwrites on every run and that no file consumes
accumulates no history, whatever frequency it runs at.

## 5. A membership test against an untyped object

```python
missing = [k for k in required_keys if k not in p]     # p is supposed to be a dict
```

`x not in y` means three different things: key membership (dict), substring (str), element membership (list). When the
loader returns a dict of *keys* and the loop iterates it, `p` is a **string**, so the test becomes a substring check on
the key's name — and the check reports nonsense while looking rigorous.

**Fingerprint:** when a check reports "all required keys missing" on every item, suspect the object before the data. The
sharp tell is a required key that goes *missing only sometimes* across otherwise identical items — that is a substring
accident (a required key of `n` is "present" in any key name containing the letter n).

Fix: normalise the container first, skip and count non-dicts, and print how many items were actually inspected, so
"no warnings" can never again read as "checked and complete".

```python
if isinstance(raw, dict):
    picks = raw.get('top') or raw.get('picks') or raw.get('all_scores') or []
checked = 0
for i, p in enumerate(picks):
    if not isinstance(p, dict):
        continue
    checked += 1
```

Prove the fix by replaying the old logic against the live data and matching the archived log line for line. A bug
fingerprint that reproduces exactly is stronger evidence than any code review.

## 6. A workflow that cannot fail cannot be ranked

Seven compute steps each wrapped in `|| echo "... failed (non-fatal)"` means every step can crash and the run stays
green — `|| echo` returns 0. If the only unguarded step is a final `git commit`, then **green = "a file changed"**, not
"the work succeeded", and the workflow's 0 % failure rate is a property of the masking, not of health.

- Classify all-masked workflows separately. They have no failure rate to compare and must not count as green *or* as
  passing.
- If a step is genuinely optional, say it once at job level with `continue-on-error: true`, where the runner records it,
instead of laundering each step individually.

## 7. Failure with zero jobs is not a red run

A run that concludes `failure` with **0 jobs** and `created_at == updated_at` never executed (startup/parse failure, or
it was dropped at the queue). It has no log and proves nothing about the code. Subtract `failure + 0 jobs` from any
fail-rate you compute, and check the workflow file at that run's head sha instead — it usually lived on a branch whose
version of the file was invalid.

```bash
gh api /repos/{o}/{r}/actions/runs/{id}/jobs    # total_count == 0 -> startup failure
```

## Verifying a landing

`raw.githubusercontent.com` can serve the pre-push content for a minute after a successful push. Confirm with the git
object, not the CDN:

```bash
git show origin/main:.github/workflows/<file>.yml | grep -n '<the change>'
```
