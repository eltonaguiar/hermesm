# custom_models.json Schema Reference

Field definitions for `C:/Users/zerou/.gemini/antigravity/custom_models.json`:

| Field | Required | Description |
|-------|----------|-------------|
| name | yes | Unique saved identifier, normally starts with `models/` |
| displayName | yes | Friendly label shown in the model picker |
| description | no | Optional subtitle shown in Custom Models list |
| provider | yes | Preset ID; use `custom` for OpenAI-compatible endpoints |
| apiFormat | yes | Wire format: `openai`, `anthropic`, or `google` |
| apiUrl | yes | HTTP(S) endpoint; for Ollama Cloud use `https://ollama.com/v1` |
| apiKey | yes | Provider key; empty string `""` for local unauthenticated endpoints |
| externalModelName | yes | Exact upstream model ID (e.g. `kimi-k3.1-pro`) |
| enabled | no | Defaults to `true`; disabled models stay saved but leave the picker |
| contextWindow | no | Max context tokens (e.g. `1000000` for 1M) |
| maxOutputTokens | no | Max output tokens per turn |
| timeout | no | Request timeout in ms (default `120000`) |
| maxRetries | no | Max retry attempts (default `2`) |

Example for Ollama Cloud Kimi K3.1 Pro:
```json
{
  "models": [
    {
      "name": "models/ollama-cloud-kimi-k3-1-pro",
      "displayName": "Kimi K3.1 Pro (Ollama Cloud)",
      "description": "Kimi K3.1 Pro via Ollama Cloud (OpenAI-compatible)",
      "provider": "custom",
      "apiFormat": "openai",
      "apiUrl": "https://ollama.com/v1",
      "apiKey": "",
      "externalModelName": "kimi-k3.1-pro",
      "enabled": true,
      "contextWindow": 1000000,
      "maxOutputTokens": 4096,
      "timeout": 120000,
      "maxRetries": 2
    }
  ]
}
```

Validation: `antigravity models list` confirms registration; `agy --model models/<slug> --print "<prompt>"` confirms generation.
