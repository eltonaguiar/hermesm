---
name: antigravity-models
description: Add custom models to Antigravity desktop app and agy CLI.
version: 1
author: Hermes Agent
license: MIT
metadata:
  hermes:
    tags:
      - antigravity
      - custom-models
      - ollama
      - agy-cli
    related_skills: []
---

# Antigravity Custom Model Configuration

Configure custom AI models (OpenAI-compatible providers including Ollama Cloud) for Google Antigravity's desktop app and CLI. Covers `custom_models.json` authoring, the `free-antigravity-cli` proxy wrapper, and the `agy.exe` CLI. Does not cover the separate Antigravity IDE (`Antigravity IDE.exe`) — that has its own adapter path.

## When to use

User wants a non-Google model (e.g. Ollama Cloud Kimi K3.1 Pro) available alongside Antigravity's built-in models in the chat picker, or usable via `agy.exe` CLI with `--model`.

## Procedure

1. **Confirm which Antigravity install is the target.** The desktop app executable is `C:/Users/zerou/AppData/Local/Programs/Antigravity/Antigravity.exe`. The IDE is a separate install at `C:/Users/zerou/AppData/Local/Programs/Antigravity IDE/Antigravity IDE.exe` — do not patch it with this skill's steps. Check for both before acting.

2. **Check if `agy.exe` exists** at `C:/Users/zerou/AppData/Local/agy/bin/agy.exe`. Run `"C:/Users/zerou/AppData/Local/agy/bin/agy.exe" models` to enumerate built-in models. This list is the baseline; custom models are not in it by default.

3. **Write `custom_models.json`** at `C:/Users/zerou/.gemini/antigravity/custom_models.json` (shared by desktop app and IDE). Format:
   ```json
   {
     "models": [
       {
         "name": "models/<slug>",
         "displayName": "<friendly name>",
         "description": "<optional>",
         "provider": "custom",
         "apiFormat": "openai",
         "apiUrl": "https://ollama.com/v1",
         "apiKey": "<Ollama Cloud API key or empty for local>",
         "externalModelName": "<exact upstream model ID>",
         "enabled": true,
         "contextWindow": 1000000,
         "maxOutputTokens": 4096,
         "timeout": 120000,
         "maxRetries": 2
       }
     ]
   }
   ```
   Validate JSON before proceeding. Leave `apiKey` blank for local endpoints without auth; never invent credentials.

4. **For `agy.exe` CLI use:** Install `free-antigravity-cli` globally (`npm install -g free-antigravity-cli`). It wraps `agy` with a local proxy on port 50998 that injects custom models into the model list. Run `antigravity models list` to confirm your model appears. Run `antigravity --model models/<slug> --print "<prompt>"` to test end-to-end.

5. **If `agy` rejects `--model` with "not recognized as a known model or custom model in settings":** The proxy injects custom models under auto-generated placeholder IDs (e.g. `MODEL_PLACEHOLDER_M4XX`), not the `models/...` name. Do not hand-type placeholder IDs — they are version-dependent and regenerate. Use `antigravity models list` as the source of truth for what is registered.

## Pitfalls

- **Antigravity desktop app does not natively read `custom_models.json` for its chat picker.** The file is only consumed by the `antigravity-add-model` proxy addon. Writing the file alone will not make the model appear in the desktop app's dropdown. Verify against `antigravity models list`, not the desktop UI.
- **`antigravity-add-model` auto-installer refuses unfamiliar runtimes.** Running `node scripts/deploy.mjs --check --resources <path>` against `antigravity.exe` returns `UNSUPPORTED_RUNTIME` when `app.asar` lacks `dist/main.js` + `dist/preload.js` hooks. Against Antigravity IDE it returns `UNSUPPORTED_IDE`. No files are changed — do not attempt manual `app.asar` repacking as a fallback without explicit user sign-off; it is fragile and version-specific.
- **`free-antigravity-cli` version mismatch.** It is tested against `agy` 1.0.0; if your `agy.exe` is newer (e.g. 1.5.9), the proxy patch may not inject models correctly. `antigravity models list` will show the model but `agy --model` may still reject it. Treat as a known limitation, not a configuration error.
- **Both Antigravity desktop app and IDE share `C:/Users/zerou/.gemini/antigravity/`**. Writing `custom_models.json` there affects both, but neither reads it natively for model injection — only the proxy addon or `free-antigravity-cli` does.
- **Never invent API keys.** Leave `apiKey` empty in `custom_models.json` if the user hasn't provided one; ask the user to fill it before testing generation.

## References

- `references/custom-models-json-schema.md` — field definitions and example `custom_models.json`
- `references/free-antigravity-cli-setup.md` — install and test commands for the proxy wrapper
