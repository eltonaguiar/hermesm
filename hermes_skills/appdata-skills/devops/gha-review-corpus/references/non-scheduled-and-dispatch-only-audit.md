# Auditing the non-scheduled workflows

The recurring question about dispatch / push / PR workflows is not "did its last run pass" but: **was it a one-off, is
there harm in leaving it enabled, and did it run recently only because someone was fixing something?**

## Procedure

1. **Enumerate locally (free).** `INDEX.json` carries `triggers`; select `triggers == ["workflow_dispatch"]`, then the
   push- and PR-only rows. No API calls needed for the census.
2. **Classify write capability from the stored YAML**, not from the name:
   `git push|safe_push|safe_commit|FTP-Deploy|lftp|ftplib|ftp\.login|INSERT INTO|UPDATE … SET|DELETE FROM`.
   Names lie in both directions — a workflow called `*-probe` may be read-only and a plain `deploy-*` may only `echo`.
3. **Separate *connect* from *upload*.** Login/`pwd`/`ls` probes are diagnostics you want to keep: they are how a
   530 gets attributed to a credential rather than a host. `put`/`STOR`/`mput`/`storbinary` are writes.
4. **The harmful subclass is executable content in a live docroot.** A dispatch-only workflow that `put`s a `.php` file
   into production and then `rm`s it is a standing capability to place executable code on a public site, triggerable by
   anyone with dispatch rights; a run cancelled or timed out between `put` and `rm` strands the file. A burst of runs on
   one day for a diagnostic whose answer is already recorded is not a reason to keep that capability.
5. **Disable rather than delete**, so the record survives: `gh workflow disable <file>.yml --repo <owner>/<repo>`.
   Deleting removes the evidence of what was tried; disabling is reversible with `gh workflow enable`.
6. **Verify the state, don't assume the command worked:**
   `gh api repos/<owner>/<repo>/actions/workflows/<file>.yml --jq .state` → `disabled_manually`. A `disable` that
   returns `403 Unable to disable a workflow that is not active` means someone already did it — that is confirmation,
   not a failure.
7. **Check whether the risk was already realized.** Request every filename the probe writes, on every host it writes to,
   and expect 404. All-404 is the finding "latent, never stranded"; one 200 is an incident to report ahead of the
   disable.
8. **Record it in the row**: `verdict BY_DESIGN`, `kind`/`workflow_state` `disabled`, `final_state`
   `DISABLED_FEATURE_RESIDUAL`, and a note naming what it uploaded, why it is not worth the capability, what stayed
   enabled, and the leftover check. A disabled workflow is never `SILENT_FAILURE`/`RED` — the defect moves into the
   reason-not-to-re-enable.

## Pitfalls

- **A duplicate writer is a hazard even when guarded.** A second APPLY-mode writer against the same production store can
  double-append what the scheduled writer already handled. Read the workflow's header comment first: it may already say
  `SUPERSEDED, DO NOT RUN` and explain that the flip happened in another workflow. Then check whether it is *already*
  disabled before acting.
- **"Never ran" is not "dead" and "ran once" is not "active".** Both are archive states; what decides is whether the
  question it answered is still open.
- **Don't sweep in the read-only probes.** Disabling the login matrix removes the tool that separates a bad credential
  from a bad host the next time a deploy turns 530.
- **Count what you disabled.** The corpus aggregates `final_state`; a batch of disables should move
  `DISABLED_FEATURE_RESIDUAL` by exactly that many rows and leave the total at the same workflow count. If a total
  changes, you edited a row rather than a state.
