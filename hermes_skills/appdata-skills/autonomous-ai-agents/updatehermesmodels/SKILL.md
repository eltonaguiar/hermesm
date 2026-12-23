---
name: updatehermesmodels
description: "Use when refreshing Hermes models: wipe caches and re-fetch."
version: 1.0.0
author: Hermes Agent
license: MIT
metadata:
  hermes:
    tags: [hermes, models, refresh, cache, providers]
    category: autonomous-ai-agents
---

# Update Hermes models

## When to Use

Run this when the model picker or provider list is stale (new models missing,
removed providers still listed, cached `/v1/models` out of date) — or when
explicitly invoked as `/updatehermesmodels`.

## What to do

Refresh the Hermes model catalog: wipe the model caches and re-fetch every
configured provider's live model list. Do not change any provider/config/credential
entries — this command only refreshes the catalog.

### 1. Wipe caches and re-fetch live model lists

Run from the Hermes install directory (terminal tool):

```bash
cd "$HERMES_HOME/hermes-agent" && python - <<'PY'
from hermes_cli.models import clear_provider_models_cache, provider_model_ids
from hermes_cli.model_catalog import reset_cache, clear_fetch_backoff
from providers import list_providers
clear_provider_models_cache()          # wipe provider-models disk cache
reset_cache(); clear_fetch_backoff()  # wipe catalog cache + retry backoff
for prof in list_providers():
    try:
        ids = provider_model_ids(prof.name, force_refresh=True)
        print(f"{prof.name}: {len(ids)} models")
    except Exception as exc:
        print(f"{prof.name}: ERROR {type(exc).__name__}: {exc}")
PY
```

- `$HERMES_HOME` is the profile home (e.g. `C:\Users\zerou\AppData\Local\hermes`).
- If a provider errors (auth/timeout/connection), report it in the summary but do
  **not** edit or remove anything unprompted.

### 2. Verify

- Confirm each remaining provider returned a live list (counts above).
- Spot-check the refreshed `provider_models_cache.json` has no stale entries for
  removed providers (e.g. opencode — should be 0 after its removal):
  `grep -c opencode "$HERMES_HOME/provider_models_cache.json"` → `0`.
- `hermes fallback list` still shows the expected chain.

### 3. Report

Return a short summary: providers refreshed (name → model count), any provider
that errored, and the verification results. No secrets, no config diffs.
