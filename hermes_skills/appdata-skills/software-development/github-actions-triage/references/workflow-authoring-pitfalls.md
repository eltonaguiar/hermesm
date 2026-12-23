# Workflow-authoring pitfalls that look like flakiness

Each of these produces a failure that reads like an external flake, so the first instinct (retry, ignore, blame
credentials) is wrong. Check these before adding a retry.

## A run's conclusion describes its `head_sha`, not `main`

Before crediting a run with fixing (or disproving) something, read `head_sha` and confirm it contains the commit you
mean. A queued or in-flight run started from an older SHA deploys the old code and looks like your change did nothing —
or worse, looks green and gets cited as validation for a fix it never contained.

```bash
git show <head_sha>:path/to/file | grep -c '<the new symbol>'
```

Do this for the run you are about to cite, not for `origin/main`.

## `if: steps.X.outcome == 'failure'` never runs after that step fails

A step whose `if:` names no status function does not execute once a predecessor has failed, even when the expression is
true. A three-attempt ladder therefore silently degrades to two:

```yaml
- id: try1
  continue-on-error: true                # conclusion: success, outcome: failure
- run: sleep 300
  if: steps.try1.outcome == 'failure'    # runs (job not yet failed)
- id: try2                               # no continue-on-error -> job state becomes failure
- run: sleep 300
  if: failure() && steps.try2.outcome == 'failure'   # required
- name: third attempt
  if: failure() && steps.try2.outcome == 'failure'   # required
```

Symptom: the step list shows `skipped` for attempts the log says were meant to run. The evidence is the step list, not a
doc reading.

Related: `continue-on-error: true` on the first attempt means its `conclusion` is `success` while `outcome` is
`failure`. Grepping the conclusion reports a green step that did not do its job — read `outcome` when auditing ladders.

## `concurrency: queue: single` replaces a pending dispatch

`cancel-in-progress: false` protects the **running** job only. The pending slot defaults to `single`, so a newer arrival
(a cron firing, another dispatch) replaces a queued run, which appears as `cancelled` with zero jobs. If you dispatched to
force a deploy and see `cancelled`, you were replaced — re-dispatch after the running job finishes and re-check the run
list instead of assuming your deploy is merely slow.

## A retry shorter than the lockout is not a retry

Measure the gap between failed attempts before choosing a backoff. Two authentication rejections sixty seconds apart
prove the window is longer than a minute; schedule the next attempt past it (`sleep 300`) rather than retrying instantly
and concluding the credentials are wrong.

## One long-lived FTP session dies mid-deploy

A single `ftplib.FTP(host, timeout=300)` reused across thousands of files raises
`OSError: cannot read from timed out object` at a later `cwd`/`stor` once the control socket expires. Per-file `except`
blocks and a payload-only retry do not cover it. Either reconnect on that specific `OSError` (restoring the working
directory) or issue a keepalive before each batch.

Deploy time is the signal: a target that uploads thousands of files over many minutes is where this appears, and a naive
"retry the whole target" doubles that time against whatever job budget exists.

## Failed logins are not always credentials

When several workflows lose the same account at the same time while one still succeeds, the account works. Compare which
host/IP, which protocol and which workflow: a 530 from every path (ftplib, lftp, a marketplace action) against one host
while another workflow uploads to the same host means a host-side login/connection limit, not a secret rotation. Say so and
stop re-editing the workflow.

## A counter named for activity can be derived from outcomes

Before trusting a metric like `total_scans` / `last_scan` / `total_signals`, read the query behind it. One derived as
`COUNT(DISTINCT scan_id) FROM <winners table>` freezes whenever nothing qualifies as a winner — the activity continued,
the name lies. Cross-check against a table that records every attempt (a scan log) before concluding the producer stopped.
