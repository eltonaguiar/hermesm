# Corpus-vs-live verdict sweep (bidirectional)

Detect STALE corpus verdicts by comparing the MIRROR's workflow copy against the LIVE file on `origin/main`, in both directions. A verdict's truth is what main has, not what the mirror holds.

## Fail-loud signature

Per workflow, reduce both copies to a signature: `(::error:: count, "exit 1" count, ::warning:: count)`. Fail-loud present ⇔ `::error:: >= 1` AND `exit 1 >= 1` AND `::warning:: == 0` (warning-swallows are the mask). A signature mismatch between mirror and live is the signal to inspect.

## Direction 1 — GREEN_VERIFIED / PROVISIONAL_GREEN sweep

For every verdict not SF/RED that has a live file, compare signature(mirror) vs signature(live):

- Live has MORE fail-loud markers than the mirror ⇒ **benign staleness** — the mirror snapshot predates main's fixes, the live file is already better. Do NOT "fix" the mirror or treat it as a defect.
- Slug absent on live ⇒ check for a **rename**: normalize both names (strip separators, lower-case) and search the live file list for a sibling. If a sibling exists, annotate `meta.json` with `live_workflow_name` so future audits resolve to the real slug; if none exists, the entry is orphaned.

## Direction 2 — SILENT_FAILURE / RED sweep

For every SF/RED verdict, if the LIVE file now shows the fail-loud signature (`::error:: >= 1` and `exit 1 >= 1` and `::warning:: == 0`), the verdict is stale — the defect was fixed on main and the corpus has not caught up. Zero hits here is a positive result: it proves the remaining SF/RED verdicts are genuinely still defective (do not keep re-probing them).

## Core pitfall: a mirror fix is NOT evidence the live repo has it

A local/corpus patch can make a workflow fail-loud in the mirror while `origin/main` still carries the old `::warning::` swallow (0 `::error::`). Measured: sidecar-status-update / what-worked-insights / validation-gates sat PROVISIONAL_GREEN from mirror evidence while live main was untouched. **Always verify the specific file on `origin/main` (```git show origin/main:.github/workflows/<slug>.yml```) before promoting a verdict.** A promotion made on mirror evidence alone is unearned until main carries the guard.

## Event-mix caveat for "no evictions / no cancellations" claims

A "0 cancelled / 0 evicted over N runs" observation only proves something if the sample could actually exhibit the event. Measured: 40 audit-dashboard runs, all `schedule` events, 0 cancelled — but 0 `workflow_dispatch` runs ever fired, so the dispatch-collision scenario was never exercised and the claim proved nothing about it. State the event mix (`schedule` vs `workflow_dispatch` vs `push`) alongside any no-cancel/no-failure finding; a sample that cannot exhibit the failure is not evidence of its absence.
