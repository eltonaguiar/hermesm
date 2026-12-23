# free-antigravity-cli Setup Reference

Installs a community proxy wrapper around `agy.exe` that injects custom models into the model list via a local HTTP proxy on port 50998.

## Install

```powershell
npm install -g free-antigravity-cli
```

Verify:
```powershell
antigravity --version
```

## Commands

- `antigravity models list` — list configured custom models
- `antigravity models add` — interactive wizard to add a model
- `antigravity models remove <name>` — remove a custom model
- `antigravity --model models/<slug> --print "<prompt>"` — test generation through proxy
- `antigravity` — start interactive chat

## Custom models storage

`C:/Users/zerou/.free-antigravity/models.json`

## Known limitation

`free-antigravity-cli` is tested against `agy` 1.0.0. If `agy.exe` is newer (e.g. 1.5.9), `antigravity models list` may show the model but `agy --model` may still reject it with "not recognized as a known model or custom model in settings." The proxy injects custom models under auto-generated placeholder IDs, not the `models/...` name. Treat as a version-mismatch limitation, not a configuration error.
