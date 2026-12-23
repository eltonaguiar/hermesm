# Wiring a verified free provider into Hermes as a custom alias

Recurring pattern: after a key survives a direct completion test, make it usable in Hermes by adding a **custom provider alias** (OpenAI-compatible). This mirrors the `regolo`, `uncensored`, and `tokenlab` aliases set up on this machine.

## Steps

1. Store the key in `~/AppData/Local/hermes/.env` as `<NAME>_API_KEY` (never in config.yaml — secrets live in `.env`):

   ```bash
   ENV_FILE="$HOME/AppData/Local/hermes/.env"
   KEY=$(cat /c/Users/zerou/diag/keys/<provider>.key)
   grep -q '^<NAME>_API_KEY=' "$ENV_FILE" || echo "<NAME>_API_KEY=$KEY" >> "$ENV_FILE"
   ```

2. Set the alias in config.yaml via `hermes config set` (never hand-edit config.yaml):

   ```bash
   hermes config set model.aliases.<name>.provider custom
   hermes config set model.aliases.<name>.model <model-id>
   hermes config set model.aliases.<name>.base_url <base-url>   # e.g. https://api.provider.dev/v1
   hermes config set model.aliases.<name>.key_env <NAME>_API_KEY
   ```

3. **Verify the real round-trip**, not just config write success:

   ```bash
   hermes chat -Q -m <name> -q "Reply with exactly: <TOKEN>_ALIVE"
   ```

   The response must echo your token. A config write that succeeds is not proof the route works — the endpoint may reject the key or the model id.

## Pitfalls

- **Never put the secret literal in config.yaml** — use `key_env` pointing at `.env`. The alias carries the env-var name, not the value.
- **The alias authenticates with its own credential.** If `key_env` is omitted, Hermes resolves the key from the alias HOST, not from the provider that was active before the switch — a missing `key_env` yields a 401 even though the provider key is fine.
- **Model id must match what the provider's API accepts.** For AMD Token Lab the API accepts no-suffix ids (`DeepSeek-V4-Flash`) while the catalog displays dated ids — test the direct API first, then use the working id in the alias.
- **Alias is session-scoped unless persisted**: `/model <name>` switches for the session; the `hermes config set model.aliases.<name>.*` lines persist it as a default. Re-run the chat verification after any config edit.
- **Pick the model id that actually answers** (see the free-provider-audit reference): a provider may serve only a subset of its catalog, so verify the specific model you alias.
- **The desktop model dropdown is served by the gateway's provider-model cache, not directly by config.yaml.** Adding models to a custom provider (e.g. `custom_providers.freellmapi.models`) updates config, but the UI list comes from `provider_models_cache.json` (lowercased ids, refreshed on gateway startup / "Refresh models"; models the router's probe drops never appear). If new models don't show, click **Refresh models** at the bottom of the picker or restart the desktop app — verify the cache mtime updated, and expand the provider row (the list top-level shows only provider names: DeepSeek, FreeLLMAPI, …).
