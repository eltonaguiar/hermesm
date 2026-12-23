# Verifying a green run actually did its work

A workflow's run `conclusion: success` is only evidence if the workflow's substantive step
actually executed. A step that is schedule- or input-gated can be SKIPPED while the rest of
the job sails through green — the run looks healthy and the core work never happened.

## The masked-skip pattern

Measured (meme-scanner-v2): the workflow's frequent success runs all had the `Scan meme coins`
step SKIPPED. The job instead ran deploy + health-check, printed stats, and reported success.
The one run that actually attempted a scan failed with `Invalid key`. So "green" said nothing
about whether scanning worked.

## Check, before trusting any green verdict

1. Look at the per-job step list, not just the run conclusion:
   `gh api repos/O/R/actions/runs/<id>/jobs` — for each job, read each step's `conclusion`
   and `status`.
2. Find the step that does the actual work for this workflow (scan, fetch, sync, publish).
   Confirm its `conclusion` is `success` and `status` is `completed`.
3. If the meaningful step is `skipped`, the run is NOT green evidence — the trigger/gate that
   should have fired it did not. Investigate why (wrong schedule match, an `if:` condition,
   input not provided) before declaring the workflow verified.
4. Only after the core step reports success should a verdict be promoted or trusted.

## Rule

A green run conclusion is a necessary but not sufficient condition for a workflow being
verified. Always confirm the core step executed before recording GREEN_VERIFIED or trusting an
existing one. Treat "deploy + health-check succeeded but the scan was skipped" as an
un-verified (or failing) workflow, not a green one.
