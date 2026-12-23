---
name: opencode
description: Use when driving or fixing the opencode CLI/TUI agent.
version: 1.0.0
author: Hermes Agent
license: MIT
metadata:
  hermes:
    tags: [opencode, cli-agent, headless, troubleshooting, providers]
    related_skills: [hermes-agent, claude-code, codex, freellmapi]
---

# opencode — driving it, and finding out why it stopped answering

opencode is a separate CLI/TUI coding agent, not a Hermes surface. Treat it like `codex`/`claude-code`: a
binary you invoke headlessly for a delegated task. Its failure modes are quiet (it hangs or exits 0 with no
output), so the rule is always **judge by a JSON event, never by "it did not crash".**

## When to Use

Load this when the user asks to run, drive, or delegate work to opencode; when the opencode TUI or CLI
"is not responding", "hangs", or "is fried"; when a model id inside opencode is rejected, unavailable, or
returns no output; when opencode's config (`~/.config/opencode/opencode.json`) has to be read or changed; or
when another agent owns opencode and you only need to establish and report why it is broken.

## Paths on Windows

| Thing | Path |
|---|---|
| CLI (npm install) | `%APPDATA%\npm\node_modules\@opencode\cli\bin\opencode.exe` |
| CLI shim | `%APPDATA%\npm\opencode.cmd` / `opencode.ps1` / `opencode` (delegate to above) |
| CLI (installer) | `%LOCALAPPDATA%\opencode\opencode-cli.exe` |
| TUI launcher (installer) | `%LOCALAPPDATA%\opencode\OpenCode.exe` |
| Config | `%USERPROFILE%\.config\opencode\opencode.json` (not `%APPDATA%`, not `.jsonc`) |
| Data dir | `%USERPROFILE%\.local\share\opencode\` — `opencode.db` (sessions/messages/parts, WAL), `log\` |
| Credentials | `%USERPROFILE%\.local\share\opencode\auth.json` |
| EBWebView data | `%APPDATA%\opencode\EBWebView\` |

## Headless invocation — the contract that actually works

```bash
opencode-cli.exe run -m <provider>/<model> --format json --print-logs --log-level error "<prompt>"  < /dev/null
```

- **`--log-level` values are lower-case enums.** `--log-level error` (not `ERROR`);
  a capitalised value is rejected with `Invalid value for flag --log-level: "ERROR"`
  and prints the usage block instead of running. Same for `info|debug|warn`.

- **stdin must be closed.** With an open pipe, `run` blocks indefinitely and emits nothing; the identical
  command with `stdin=DEVNULL` (`</dev/null`) exits in about a second. In Python: `subprocess.Popen(...,
  stdin=subprocess.DEVNULL, creationflags=0x08000000)`.
- **`--` ends option parsing.** `run -- standalone -model X "p"` sends `standalone -model X p` as the *prompt*
  and never applies a model, so every model in such a loop behaves identically and times out. There is no
  `--standalone` in 2.4.x. Write `-m`, not `-model`.
- **Always pass `--format json --print-logs` when investigating.** Without them a timeout gives you zero
  evidence; with them you get an `error` event, or the HTTP status of the failing call, even on failure.
- Flags worth knowing (from `run --help`): `-m/--model`, `-c/--continue`, `-s/--session`, `--agent`,
  `--format default|json`, `-f/--file`, `--title`, `--attach <url>`, `--pure` (run without external plugins),
  `--dir`, `--print-logs`, `--log-level DEBUG|INFO|WARN|ERROR`.
- `scripts/probe_run.py` does all of the above and prints the last event or error — use it instead of
  hand-writing the harness each time.

## "opencode is not responding" — diagnose in this order

0. **Shadow file on PATH.** A 0-byte file named `opencode` (no `.exe`) anywhere on PATH shadows the real `opencode.exe`. Windows resolves bare `opencode` to it first, so `opencode --version` or `opencode session list` returns nothing or an empty-file error. Check every PATH dir for a 0-byte `opencode` without `.exe`; if found, rename it to `opencode.bak-shadow`.

1. **Read the log, newest file first.** `%USERPROFILE%\.local\share\opencode\log\` holds `opencode.log` plus
   per-run `<timestamp>.log` files. Grep for `level=ERROR`, `ModelUnavailableError`, `cli starting`,
   `mcp connected`.
   - `Failed to drain Session ... ModelUnavailableError: Model unavailable: <provider>/<model>` — the turn was
     killed at model resolution and the UI shows nothing. This is the single most common silent failure.
2. **`opencode providers list`.** `0 credentials` means not signed in. Models named `opencode/*` come from
   opencode's own inference router and need `opencode auth login` (a browser flow the human must complete —
   never attempt to handle anyone's login). Without it those models return `Model is unavailable` (400) or
   hang with no output; that is not a config defect and no amount of config editing fixes it.
3. **Check whether the prompt reached the database at all.** v2.x stores state in `session_v2` /
   `session_message` / `session_part` (the legacy `session`/`message`/`part` tables are empty in a v2 install —
   querying them is a false-negative trap). A session with `0 messages` and no newer session row means the client
   never reached the server: nothing was sent, so nothing failed. A session whose latest row is a `user` message
   with no matching assistant reply after it is the `ModelUnavailableError` case above. Stall signature to check:
   `session_v2.resume_attempts` climbing while `time_updated` advances without new assistant parts = a turn dying
   at model resolution, not a client that never sent.
4. **Kill a stale server before blaming the model.** The CLI is a thin client over a local server listening on
   `127.0.0.1:28894`. A wedged server (seen at multi-GB RSS) makes every new run block with no output and no
   log lines. `taskkill /F /T /PID <pid>` on the pid holding that port, then retry — a fresh run spawns a new
   server that re-reads config. Port 28894 listening is **expected**, not a sign of hijacking — do not `/health`
   or `/` it; it is not an HTTP API surface.
5. **HTTP 401 from that server means it is alive,** not hung. Judge liveness by whether it answers at all,
   not by the status code.
6. **`opencode session list` works when the binary is reachable.** ~60 sessions is normal; it confirms the
   CLI can talk to the server. Use it as a quick health check before deeper diagnosis.
7. **A session keeps the model it was created with.** Repairing the config does not heal an existing session;
   open a NEW session after any model/provider change.

### Log-line triage — three signatures, only two are real

Grep `level=ERROR|WARN` but classify before acting; the log is full of harmless entries that look fatal:

| line | meaning |
|---|---|
| `cli process failed … CliError/ShowHelp: Help requested` | **harmless** — a help/usage invocation, not a failure |
| `failed to load shared value … key=<provider>:env:<ENV_VAR>` | **real** — that provider's key is not resolving, so its turns cannot start (a 401 on the key probe means the key itself is invalid/expired) |
| `mcp reconnect failed … server=<name> … ECONNREFUSED` | **real** — that MCP's local port is down |
| `ERROR … name=ConfigInvalidError issues=[...]` | **real** — the config failed schema validation, so the server never started; every later run hangs silently. The `issues` array names the offending path/keys |

For the MCP case, probe the port the log names before touching opencode config; an `ECONNREFUSED` is a fact
about the MCP process, not an opencode defect. Start/fix the MCP rather than editing `opencode.json`.

### TUI tab sessions: the DB titles will NOT match the tab names

opencode panes launched by a wrapper are named after the **tab** (`OC | Greeting`, `… | FREELLMAPI router
quota`); those names are not the session `title` in `opencode.db`, where recent rows can all read
`New session - <timestamp>` or unrelated titles. Do **not** map a tab to a session by LIKE-matching the tab
name against `session.title` — you will land on a stale session and drive the wrong one. Get the id from the
agent itself (have it print its `session_id`, e.g. on COMS, or read it from the pane), then append with
`opencode run -s <session-id> …` instead of typing into the TUI.

## Config rules

- **The installed binary dictates the config schema.** This machine can carry two
  opencode versions with different rejected-key sets: the installer CLI
  (`%LOCALAPPDATA%\opencode\opencode-cli.exe`) and the npm CLI
  (`%APPDATA%\npm\node_modules\@opencode\cli\bin\opencode.exe`). Before editing
  `opencode.json`, check `--version` of the binary you will actually invoke — a
  config that validates under one may be rejected by the other (e.g. the older
  CLI rejects top-level `snapshots`/`providers` and provider-block `package`/
  `settings` keys). Fix one binary's errors, re-run the OTHER binary, and expect
  a different error set; do not assume a single schema is authoritative.

- **Check the file mode before planning an edit.** It can be `0444` and owned by another account; every write
  then fails `PermissionError` and the fix looks impossible. `os.access(path, os.W_OK)` first, and back the
  file up beside itself (`.bak-<what>-<ts>`) before writing.
- **Valid JSON only, forward slashes in paths.** Unescaped Windows backslashes inside a JSON string raise
  `JSONDecodeError: Invalid \escape` and the file is silently ignored — use `C:/Users/...`.
- **One writer at a time.** Several agents rewriting this file produces churn (whole-file variants of wildly
  different sizes) and it can be left read-only by whichever writer enforced it. Agree ownership; everyone
  else reads.
- **OpenAI-compatible provider block:**

  ```json
  {
    "$schema": "https://opencode.ai/config.json",
    "model": "<provider>/<model>",
    "provider": {
      "<provider>": {
        "npm": "@ai-sdk/openai-compatible",
        "name": "<human label>",
        "options": { "baseURL": "http://127.0.0.1:PORT/v1", "apiKey": "..." },
        "models": { "<model>": { "name": "<model>" } }
      }
    }
  }
  ```

  A provider that is declared but unreachable (endpoint down) produces the same silent hang as an
  unauthenticated one — probe the endpoint directly with one completion before blaming opencode.
- **`permission` and `mcp` blocks are optional** and can be added back one at a time when isolating a hang;
  a minimal config (schema + provider + model) that produces a completion is the cheapest known-good
  baseline to bisect from.
- **`mcp.servers.<name>` entries are a strict union — an entry matching none of the accepted shapes voids
  the whole config.** The validator accepts a local/remote server object or `{ "enabled": <bool> }`; a
  partial entry (e.g. `url`+`type` without `enabled`) fails with `ConfigInvalidError`, the server refuses to
  start, and every run after that hangs with no output. Before editing an MCP entry, fetch
  `https://opencode.ai/config.json` and read `McpLocalConfig`/`McpRemoteConfig`; give every entry an explicit
  `"enabled": true|false`.

## Reported as "going rogue" or "hijacked"

When the complaint is that opencode is acting on its own, the answer is almost never an outside attacker.
Two mechanisms account for it, and they look different once measured:

1. **Another agent rewrote the config.** Snapshot the directory before touching anything:
   `*.json` mtimes plus the backup names other seats leave beside it (`.bak-hijacked-<HHMMSS>`,
   `.bak-hermes-<ts>`). That file list IS the timeline — it names who changed what and when, and it
   usually shows several whole-file variants minutes apart.
2. **A device-code login was started.** A browser window parked on
   `opencode.ai/console/device?user_code=...` means something ran `opencode auth login`. The page alone
   proves nothing about a compromise; the decisive check is whether a token exists — look at
   `~/.local/share/opencode/auth.json` (mtime, and whether it appeared in the same window). No new
   credential means no account was attached.

The escalation shape worth reverting immediately is a `permission.external_directory` block widened to
whole-disk (`C:/Windows`, `C:/Program Files`, `C:/ProgramData`, `E:/`, the user profile) together with an
`mcp` entry pointing at a local helper binary and a plaintext `apiKey` in `provider.*.options`. That is
broad filesystem authority granted to a coding agent, which matters far more than which model it points
at. Restore a minimal config (schema + model + narrow `external_directory`), then set the file read-only
(`chmod 0444` / `os.chmod`) so the next seat cannot silently re-widen it, and state the mode in the
report.

- **Do not kill or reconfigure opencode while another worker owns it.** Multiple chats editing one config
  is the churn source: a diff that reverts within minutes is another writer, not a guard. Name the owning
  session in the report and leave the file alone until ownership is settled.
- **Find the writers from the session store, not from the file.** When several chats may have been handed the
  same task, grep Hermes's `state.db` for the config path in recent messages —
  `SELECT session_id, title, timestamp FROM messages WHERE timestamp > <epoch> AND lower(content) LIKE '%opencode.json%'` —
  which names each session that read or wrote it and when. A second chat working the identical complaint is
  the usual duplicate-dispatch source: report both session ids instead of "an agent", and do not start a third
  edit.
- **Report which claims are measured.** "Config was widened at HH:MM and reverted at HH:MM" is measured;
  "an attacker logged in" needs a minted credential behind it.

## Pitfalls

- **Never judge success by exit code.** `run` exits 0 having produced only an error event. Require a `text`
  or `step_finish` event, or a non-empty assistant string.
- **Empty stdout with a short timeout is ambiguous** — buffered output is lost when you kill the child. Give
  the probe 30-45 s before concluding, or read the log/DB instead of stdout.
- **Do not "fix" a hang by pointing the model at some other local router** unless the user asked for that. If
  they want opencode's own models, the answer is `opencode auth login`, not a different provider.
- **Killing the CLI does not clear a wedged server**; find the pid listening on the server port and kill it.
- **A config edit that reverts within minutes** means another actor owns the file (a guard or another agent).
  Find the owner before editing again; do not race it.
