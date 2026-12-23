# Red-classification discriminators

Rules that decide *which* kind of red a workflow is, cheaply, before any repair. Each one turns a
plausible-but-wrong diagnosis into a single check.

## "File not found" on a runner is a workspace defect, not a dead path

Before editing a workflow to "fix a missing file", take the `head_sha` the run checked out and ask
git whether the path exists there:

```bash
git cat-file -e <run_head_sha>:<path> && echo PRESENT_AT_RUN_COMMIT
```

`PRESENT_AT_RUN_COMMIT` alongside a log line like `python: can't open file
'/home/<user>/<runner>/_work/<repo>/<repo>/<path>'` means the commit has the file and the workspace
lost it — a stale or partial self-hosted checkout. Sibling signatures of the same class: a bare
`cd <subdir>: No such file or directory`, and `FileNotFoundError` on a script the tree plainly
ships.

Fixes, most durable first:

1. Move the job to a hosted runner when it needs nothing repo-local. This removes the class rather
   than guarding against it.
2. Call the repo's workspace-recovery action immediately after checkout.
3. Give the step a preflight that names the cause, not the symptom:
   `test -f "$GITHUB_WORKSPACE/<path>" || { echo "::error::workspace stale, file absent after checkout"; exit 78; }`,
   and use absolute `cd "$GITHUB_WORKSPACE/<dir>"` instead of a relative `cd`.

Also check `runs-on` for the variable-expression form (`${{ vars.X || 'ubuntu-latest' }}`): it routes
to whatever label the variable names, so a job can land on a self-hosted box with no code change and
no diff to blame.

## A floor/threshold gate must test the metric it names

A check documented as "fail if the headline correlation is below X" that loops over **every** ranked
entry and exits on the first one below X is red by construction as soon as the report carries
several slices. The failure text (`|spearman|=0.09999 below threshold 0.10000`) then reads like a
data verdict that "just barely" missed, and the obvious next step — a discussion about lowering the
floor — is wasted.

Diagnose by counting: if most entries sit below the floor permanently, the loop is the bug, not the
data. Rewrite it to gate the best/headline metric, emit a named `::warning::` per weak slice, and add
a separate warning for a NEGATIVE correlation — that inversion is usually the finding the threshold
was hiding ("higher confidence predicted worse PnL"). Verify by running the tool against the real
report: warnings fire, exit code stays 0.

Same shape elsewhere: a gate that fails when *any* item is imperfect, where the intent was "fail when
*nothing* is good".

## Per-workflow latest status with no API

When the ask forbids the API (quota, or an operator instruction) the UI still answers:

- `…/actions?query=workflow%3A%22<display name>%22` returns that one workflow's runs newest-first, so
a single page load gives its current conclusion. Loop the workflow list through it to build a
latest-status table.
- `…/actions?query=is%3Afailure` pages normally (`&page=N`) and is the failure census.
- The workflow **list** page (`/actions`) is virtualised: `?page=N` returns the same ~50 links every
time. Never derive a denominator from paging it.
- The run page's **Annotations** block names the failing step and often the exact message; read it
before opening a log.
- Job logs render on the job page and are large; a truncated read usually spills the full text to a
file path printed in the response — follow that path rather than re-reading with a bigger window.

## Watchdogs: a wrong display name is a permanent false green

A workflow name that does not match renders as no rows, the check returns nothing, and a silent
watchdog reports "no new failures" forever. Probe the watchlist once through the same lookup the
watchdog uses and drop every entry that comes back empty; keep the mapping table in the script so the
next editor can see which names were verified.

Pre-seed the watchdog's state file with the CURRENT run ids before arming it, or the first tick
reports every known red as new and the operator learns to ignore the channel.
