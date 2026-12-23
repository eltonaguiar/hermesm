# Where a model id lives (Kilo Code + litellm on Linux)

## Surfaces, in the order they matter

| # | Surface | Path | Shape | Effect if stale |
|---|---------|------|-------|-----------------|
| 1 | Proxy config | `~/<repo>/litellm_config.yaml` | `model_list: [{model_name: <alias>, litellm_params: {...}}]` | alias not served |
| 2 | Picker (remote/SSH) | `~/.vscode-server/data/User/chatLanguageModels.json` | list of groups `{name, vendor, apiKey, apiType, models:[{id, name, url, toolCalling, maxInputTokens, maxOutputTokens}]}` | dropdown offers dead ids → 400 on click |
| 3 | Picker (machine scope) | `~/.vscode-server/data/Machine/chatLanguageModels.json` | same | same |
| 4 | Picker (desktop) | `~/.config/Code/User/chatLanguageModels.json` | same | same |
| 5 | Agent CLI/provider config | `~/.config/kilo/kilo.jsonc` | `provider.<name>.options.baseURL` + `provider.<name>.models{<id>:{name, tool_call, cost, limit}}` | `ProviderModelNotFoundError` at prompt time |
| 6 | **Session pin** | `~/.local/share/kilo/kilo.db` → `session.model` | JSON string `{"id":"<alias>","providerID":"<provider>","variant":"default"}` | resumed session and its compaction keep sending the dead id regardless of the dropdown |
| 7 | Key env | proxy process environ, exported by its start script from a secrets file | `GEMINI_API_KEY`, `ANTHROPIC_API_KEY`, … | 401 / `InvalidURL` on that deployment only |

Windows mirrors: `C:/Users/<user>/.config/kilo/kilo.jsonc`, `C:/Users/<user>/AppData/Roaming/Code/User/chatLanguageModels.json`. Fix the host the user names — patching the other one is a wasted pass and reads as not listening.

## Symptom → cause

| Symptom | Likely cause | Check |
|---|---|---|
| `Invalid model name passed in model=X` (400) | X is in a picker/pin but not in `/v1/models` | diff consumer lists vs served ids |
| `ProviderModelNotFoundError … Model not found: prov/X` from a compaction/summarizer stack | session-level pin, not the picker | `session.model` in the app DB |
| Switching the dropdown changes nothing | existing session keeps its pin | same |
| One alias 401 / `InvalidURL`, neighbours fine | that deployment's key env is malformed | key length, whitespace, prefix |
| Alias answers as a different vendor | primary failing, fallback answering | returned `model` field |
| Alias 410/404 from upstream | model retired by the provider | provider changelog; remove alias |

## DB work against a live process

```python
c = sqlite3.connect(db, timeout=60); c.execute("PRAGMA busy_timeout=60000")
c.execute("SELECT id, model FROM session WHERE CAST(model AS TEXT) LIKE '%<stale>%'")
# parse the JSON, keep providerID, rewrite id, commit, then re-count invalid pins
```

Scan only `session.model` (plus small config tables). A `LIKE` sweep over `message.data` / `part.data` / `event.data` on a multi-GB DB returns hundreds of history hits — all noise.

## Rewriting a picker group without losing its shape

Keep the group's `name`/`vendor`/`apiKey`/`apiType` and each model's `url`/limits; clone one existing model entry as the template and change only `id`/`name`. Rebuilding a group from scratch drops `url`, and every model then posts to the wrong endpoint.

## Keys from a secrets file

```bash
DB_PASS=$(python3 -c "import re;[print(l.strip()) for l in open(SECRETS) if re.fullmatch(r'prefix[A-Za-z0-9_!@#.${}-]{6,}', l.strip())][:1]")
```

Read in-process; never `grep` the file into the transcript. Sanity lengths: ~39 for Gemini `AIza…`, 100+ for Anthropic `sk-ant-…`, 64 for Cloudflare. A value 20+ chars longer than expected, or containing a space, is the annotation, not the key.
