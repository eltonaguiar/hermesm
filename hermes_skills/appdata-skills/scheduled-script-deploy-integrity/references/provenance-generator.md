# Provenance generator and review clock — recipe

Depth for `scheduled-script-deploy-integrity`. Two tools plus one wiring step make the deployed-script record
generated, current and actionable.

## 1. Builder — rebuild the canonical from disk

Inputs: the scripts folder (default `%LOCALAPPDATA%\hermes\scripts`), the canonical JSON, and the repo tree used to
classify. Output: canonical JSON with `sort_keys=True, indent=1` and a trailing newline so runs are byte-comparable.

Per file (skip `.bak*`, `.copy-*`, `.stale-*`):

| field | source |
|---|---|
| `dispatch256`, `size`, `mtime` | computed from disk, never hand-written |
| `owner`, `origin`, `purpose`, `reason`, `recorded_utc`, `reason_corrected_utc`, `not_reviewed_since*`, `superseded_reason` | preserved from the previous entry |
| `kind` | `shim` if the file is small and names itself in its body; `copy` if it hashes equal to a repo tool of the same name; otherwise `provisioned` |

State transitions:

- new file → `reason: not yet reviewed: discovered on disk by <tool>`, plus `not_reviewed_since`
- hash changed → `reason: CHANGED since last generation - re-review required`, previous reason into `superseded_reason`,
  `not_reviewed_since` reset to today
- file gone → keep the entry, `reason: no longer on disk - retained as a record, not deleted`
- entry still unreviewed but has no `not_reviewed_since` → stamp today and set `not_reviewed_since_estimated: true`

Flags: `--check` prints counts (`entries | new | changed | vanished`, per-kind totals) and exits 9 when the file
would differ; `--write` rewrites it; no flag behaves like `--write` when something changed.

Idempotency is the whole contract: run it twice and `--check` must exit 0. The two bugs that break it are a carried
field missing from the preserved list, and a stamp that is re-derived instead of preserved — both surface as `--check`
rc=9 immediately after a `--write`, so the loop is fast.

## 2. Escalation — give unreviewed entries a clock

Reads the canonical, decides from `reason` + `not_reviewed_since`, writes one state file
(`docs/<area>/unreviewed_escalations.json`: `script -> {card, week, since, created_utc}`).

```
for each entry:
  unreviewed = reason.startswith("not yet reviewed" | "CHANGED since last generation")
  if held card and not unreviewed: complete(card), drop from state      # reason written → close
  if not unreviewed: continue
  age = today - not_reviewed_since
  if age < days: too_young
  elif held card for this ISO week: skipped
  else: create card (idempotency key unreviewed-<script>-<year>-W<week>), record state
```

Parameters worth keeping: `--days` (7), `--limit` (5 cards per run), `--today YYYY-MM-DD` and `--dry-run` for tests.
Exit 0 always — the caller renders it as a row that cannot fail the run.

Card body should carry: the current recorded reason, the date it entered review-needed state (say so when estimated),
and the instruction to update the reason through the builder so the next run closes the card.

## 3. Wiring

- `check_all.py --refresh` → builder `--write` → sync canonical to deployed → escalation → the rest of the checks.
- Refresh row leads with new files: `1 not yet reviewed (foo.py) - ok: wrote canonical ... | ok: generated ...`.
```
msg = " | ".join(f"{'ok' if rc == 0 else 'FAIL'}: {txt[:60]}" for rc, txt in steps)
if new_scripts:
    msg = f"{len(new_scripts)} not yet reviewed ({', '.join(new_scripts[:3])}) - " + msg   # count first: rows truncate right
```
- Cron keeps running a shim that calls `check_all.py --refresh`; the refresh cannot be forgotten because it is part of
the thing the job already runs.

## 4. Test matrix

| case | how | expected |
|---|---|---|
| idempotent | run builder twice | `--check` rc=0 both times |
| new file | add `zz_probe_<rand>.py` | "new 1", row reads `1 not yet reviewed (zz_probe_… )`, run rc=0 |
| changed file | append a comment to a provisioned script | "changed 1", `--check` rc=9 |
| vanished entry | inject a fake entry, regenerate | retained, marked `no longer on disk` |
| divergence | edit deployed copy, run audit | rc=9 `DIVERGED - canonical <a> != deployed <b>` |
| escalation fires | inject `not_reviewed_since` 8+ days old, `--limit 1` | one card, state file written |
| no duplicate | rerun same week | `already carded this week 1`, no new card |
| closure | write a real reason, rerun | card `done`, state entry removed |

Use uniquely-named probes (`zz_probe_<uuid6>.py`) and prune their entries afterwards, otherwise a re-added probe
returns as `CHANGED` instead of `new` and the test reads wrong.

## 5. Failure modes seen in practice

- Builder output parsed only for its last line → new files never reported. Parse the `NEW` lines and lead with them.
- A carried-through stamp dropped because it was absent from the preserved-field tuple → `--check` rc=9 on run two.
- A stale COPY left in the scripts folder instead of a shim → audit prints `stale` and marks it CRITICAL, exactly as
the shim policy predicts.
- `subprocess` used inside a script whose import line omits it → crash with empty stdout and rc=1, easy to mistake
  for a silent failure. Read stderr.
