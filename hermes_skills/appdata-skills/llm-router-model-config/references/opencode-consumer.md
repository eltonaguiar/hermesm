# OpenCode (CLI/TUI) as a router consumer

## Where things live

- Config: `~/.config/opencode/opencode.json` (Windows: `C:\Users\<user>\.config\opencode\opencode.json`; Linux boxes often use `opencode.jsonc`).
  `%APPDATA%\opencode` is the desktop app's WebView/Edge data — **not** the config. Editing it changes nothing.
- `opencode debug paths` prints home / data / bin / log / cache / config / state. Use it instead of guessing on either platform.
- data `~/.local/share/opencode` — `auth.json` (one credential per provider id), `opencode.db` (sessions, messages, ~hundreds of MB), `log/`.
- state `~/.local/state/opencode` — `model.json` (recent picks + per-model variants), `kv.json` (UI prefs, `skipped_version`), `service.json` (`{id, version, url, pid, password}` of the running daemon).
- cache `~/.cache/opencode` — `models.json` catalog, `version`.

## Check the binary before the config

`opencode --version` AND `(Get-Command opencode).Source` / `which opencode`. A stale standalone install (`%LOCALAPPDATA%\opencode\opencode-cli.exe`, e.g. 1.4.x) can sit beside the npm-global build (`%APPDATA%\npm\node_modules\@opencode\cli\bin\opencode.exe`, e.g. 2.4.x) that is actually on PATH, and the two accept different config schemas. Diagnose and test with the binary the user launches; a file that validates on one is rejected by the other.

## Schema drift between versions

- 2.x accepts `mcp.servers.<name>`, and still accepts the flat `mcp.<name>` map (flagged `deprecated` in `https://opencode.ai/config.json`).
- 1.4.x requires the flat map and rejects the wrapper: `Invalid input mcp.servers`.
- Therefore the **flat `mcp.<name>` shape is the cross-version one** when two installs share a config dir.
- `opencode models` is the cheap validation gate: rc 0 plus a long sorted `provider/model` list means the file is valid; a bad file prints `Error: Configuration is invalid at <path> ↳ <reason>` and exits 1 before any model resolution.

## Never reuse a built-in provider id for a custom endpoint

`opencode` is the built-in Zen provider. Defining `provider.opencode` with `options.baseURL` **merges** into it: `opencode models` then shows the built-ins plus the custom model, and every `opencode/*` model is sent to the custom baseURL and fails auth. Give the custom block its own id (`<name>-free`) and leave built-ins untouched.

## A masked key authenticates as 401

A value reading `sk-or-...40ae` in a config file or in `auth.json` is a placeholder, not a secret — it cannot work no matter which field it sits in. Enumerate candidates (`sk-or-v1-[A-Za-z0-9_-]{40,}`), then validate each with `GET https://openrouter.ai/api/v1/key` (200 = live) before wiring it anywhere. If the local router also 502s that vendor's route, the router's upstream key is dead too — a verified local alias is the only working substitute until a live key exists.

## Global flags come before the subcommand

`--print-logs`, `--log-level`, `--standalone`, `--server`, `--pure` are root flags:

```
opencode --print-logs --log-level debug --standalone run -m provider/model "message"
```

Placed after the subcommand they return `Unrecognized flag: --x in command opencode run`, which reads like a config error but is argument placement. `run` also accepts `--format json`, `--session`, `--agent`, `--auto`.

## Triage ladder for a CLI that will not answer

1. `opencode models` — config validity and provider surface in one shot.
2. Version + install path when the file validates but behaviour does not match.
3. Root-flag debug run, then read the newest `~/.local/share/opencode/log/*.log`: the client logs `spawning process ... serve --stdio --port 0`; server-side lines land in the same dir.
4. `serve --stdio --port 0` handshake is one JSON line, `{"url":"http://127.0.0.1:<port>"}`, produced in well under a second. Test it directly (spawn it, keep stdin open, read one line) to separate server boot from client orchestration.
5. `Get-NetTCPConnection | Where-Object {$_.OwningProcess -in (opencode pids)}` — an outbound 443 connection with no connection to the model baseURL means the process never reached the model call.
6. A wedged `serve --service` daemon (multi-hundred-MB RSS, hours old) plus orphaned `run` clients queues every new invocation behind them: kill the stale `run` children and the daemon, then retest. Sessions live in `opencode.db`, so a daemon restart does not lose history.

## `run` hangs because stdin is an open pipe — close it

`opencode run` with an inherited/open stdin never exits and prints nothing, which looks exactly like a wedged daemon or a dead provider. Give it a closed stdin and the same command returns in about a second:

```python
subprocess.Popen([cli, "run", "--format json", "-m", "<provider>/<model>", "msg"],
                 stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT)
```

- `stdin=subprocess.DEVNULL` is the fix, not a workaround: an open pipe puts `run` into an interactive wait that no provider can satisfy.
- This affects scripted/headless invocations only. The TUI supplies a real terminal, so a TUI that does not answer is a different defect (config/model resolution — see below), never the stdin issue.
- `--format json` turns the answer into one parseable line and guarantees non-empty stdout, so "it worked" is a fact rather than a rendering assumption.
- Without it, an error also exits fast but silently: `{"type":"error",...,"message":"Model not found: <provider>/<model>"}` when the provider block is missing.

## `Model not found: <provider>/<model>` means the config lost the provider, not that the id is wrong

Before probing the router or renaming the model, parse the config. A file that fails to load is silently ignored, opencode falls back to built-ins, and every custom id then reads `Model not found`.

The common cause is Windows paths: `"C:\Users\zerou\*": "allow"` is invalid JSON (`Invalid \escape`), because a JSON string cannot carry a bare backslash. Every `C:\` inside a string must be `C:\\` (or use forward slashes). Validate with a one-line `json.load` before blaming the model.

## Restore from a backup, then confirm which file the daemon reads

Multiple writers (a running app persisting its model choice, plus any agent editing the same file) leave a trail of `opencode.json.bak-*` files at different sizes. When the live file is broken:

1. `json.load` each candidate and pick the newest one that parses and still contains the provider block with the `baseURL` you want.
2. Restore that, do not hand-repair the mangled one.
3. Kill every `opencode.exe` (`taskkill /F /IM opencode.exe`) so no old process rewrites the file, then start a **new** session — config is read at startup only.

## The config file can be rewritten under you

A running opencode process can persist its own model choice and drop whole blocks — a `provider` map written minutes earlier disappeared and `model` reverted to a built-in id, with the file's mtime moving while nothing else was touched. After writing: re-read the file, assert the provider keys are still present, re-check mtime ~20s later, and keep a known-good copy outside the config dir to restore from. Model selection also lives in state `model.json`, so a resolved `model` in `debug config` may not match the config file — read the state file before concluding the config was ignored.
