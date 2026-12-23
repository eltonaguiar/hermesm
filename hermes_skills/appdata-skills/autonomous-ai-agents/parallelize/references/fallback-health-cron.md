# Automatic fallback health-check cron

Keeps the Hermes fallback chain from silently rotting into dead routes (the 401/404
class that kills delegated batches). Pattern built 2026-12-06: a script-only cron
probes every fallback provider, prints the health split plus a config-order
verdict, and only rewrites `fallback_providers` (warm-first) when run with
`--apply`.

## The script (`~/AppData/Local/hermes/scripts/fallback_health_check.py`)

- Loads API keys from `~/AppData/Local/hermes/.env` (never prints them).
- Probes each route in `ROUTES` with a tiny completion (`say OK`): axforge
  (qwen3.8-27b), freellmapi router (`auto:reliable`), tokenharbor
  (`deepseek-v4-flash:free`), mercury (UNRATED when no endpoint).
- Classifies WARM / DEAD / UNRATED, always printing the warm/dead split and a
  final `FALLBACK_HEALTH_OK all-warm` / `FALLBACK_HEALTH_DEGRADED n dead` line.
- Then (on every run, including all-warm runs) compares the observed health with
  the `fallback_providers` order in `config.yaml` and prints exactly one
  `config-order:` verdict:
  - `OK -- already ranked warm-first`
  - `DIFFERS -- dry-run, config.yaml NOT written`
  - `UNVERIFIED -- <reason>` (PyYAML missing, unreadable/unparseable config, no
    entries). NEVER a bare "order OK": an unverified run must not read as evidence.
- Writes are opt-in only: `python fallback_health_check.py --apply`. `--apply`
  replaces just the block (found by indentation, not by a hardcoded next key),
  renders it with `yaml.safe_dump`, then refuses to write unless the result
  parses, `fallback_providers` equals the proposed list exactly, and every other
  key is unchanged; the swap is temp-file + `os.replace`, followed by a read-back
  check that restores `.bak-fbhealth` on mismatch.
- Never key entries by provider: six distinct `custom:freellmapi` models share one
  provider name, so a provider->entry map collapses them into copies of the last.
- Env overrides for testing: `HERMES_CONFIG_PATH`, `HERMES_ENV_PATH`.

## The cron registration (script-only watchdog)

```
hermes cronjob create \
  --name fallback-health-check \
  --schedule "every 60m" \
  --script fallback_health_check.py \
  --no-agent \
  --deliver origin
```

- `no_agent=true`: the script IS the job; stdout is delivered verbatim; empty
  stdout sends nothing. Keep the script quiet-when-healthy so the cron only
  pings on problems.
- `deliver origin` surfaces DEAD-provider warnings into the chat.
- The cron registers the script with NO flags, so the scheduled job reports the
  order and never edits `config.yaml`. Reorder deliberately by hand with
  `--apply` when you agree with the ranking.

## Why

The live fallback chain rots on its own: providers exhaust free quotas
(tokenharbor `:free` 429 until ~2026-12-09), paid keys lapse (402/401), and
model IDs get renamed upstream (404). A manual probe fixes one point in time;
the hourly cron keeps the chain warm and self-healing without a human.

## Pitfalls

- Do not give this job a second writer. `scripts/adjust_fallbacks.py`
  (`hermes-fallback-adjust`, every 6h) enforces a static desired order, so the
  two fight: each health reorder got reverted at the next adjust run, and the old
  adjust version rewrote the *whole* file with `yaml.dump` (reflowing/erasing
  everything else) just to move one entry. Adjust is now reorder-only
  (refuses to add or remove entries) and replaces just the block.
- A provider-level ranking cannot distinguish sibling models under one provider
  name, so "warm-first" only ever moves *unsampled* models relative to sampled
  ones. Treat a `DIFFERS` line as a question, not a defect.
- 2026-12-07 incident: runs at 18:47/19:48 printed `config-parse skipped:
  ModuleNotFoundError: No module named 'yaml'` after the warm/dead split, and the
  20:49 run did reorder (`gemma-4-31b-it` #9->#6) once PyYAML appeared in the
  venv. The write itself was a valid permutation, but nothing verified it and the
  pre-20:49 file had already been reflowed wholesale by adjust_fallbacks.
- A provider flagged DEAD because of a transient 429 (e.g. axforge free tier =
  1 concurrent call) is still correct to demote momentarily — the next probe
  re-promotes it when it clears. Reorder convergence prevents flapping.
- Never put API keys in the config; the script reads them from `.env` only.
- If `~` differs on the target box, adjust ENV_PATH/CFG_PATH constants.
