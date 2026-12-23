# Diagnosing `hermes doctor` warnings and toolset gates

`hermes doctor` is a full suite (npm audits, API probes, DB probes, MCP scan) and
routinely runs for minutes. Work the warnings without waiting on the whole thing.

## Probe one gate directly instead of re-running the suite

`hermes_cli/doctor_tools.py::_check_tool_availability` just calls
`tools.schemas.check_tool_availability()`, which returns `(available, unavailable)`. Run it
yourself — a few seconds, and it is the same function the doctor reports from:

```python
import subprocess, os
venv_py = r"<HERMES_HOME>\installs\<install>\environments\<env>\venv\Scripts\python.exe"
proj    = r"<HERMES_HOME>\hermes-agent"          # PROJECT_ROOT
code = ('import sys, json; sys.path.insert(0, r"%s");'
        'from tools.schemas import check_tool_availability as c;'
        'a,u=c(); print(json.dumps({"ok":a,"bad":u}))') % proj
env = {**os.environ, "HERMES_HOME": r"<HERMES_HOME>"}
subprocess.run([venv_py, "-c", code], env=env, cwd=proj, capture_output=True, text=True, timeout=200)
```

Run it with the STAGED venv python and `cwd=PROJECT_ROOT`; the plain interpreter has no
`tools` package on `sys.path`. `cronjob` can read unavailable in this probe purely because the
subprocess lacks the cron store — cross-check that one against the doctor output before treating
it as a finding.

## Classify an unavailable toolset before touching it

Each `unavailable` entry carries `env_vars` / `missing_vars`:

- **Named env vars** (e.g. `DISCORD_BOT_TOKEN`, `XAI_API_KEY`) → a credential the user must supply.
  Check `auth.json` (`credential_pool.<provider>`) and `.env` first; an EMPTY pool list plus an
  absent env var means the provider probe's HTTP 400 is "no key", not a broken endpoint. Say that
  instead of hunting for a config bug.
- **No env vars, detail "system dependency not met"** → a plugin/external-service dependency.
  Read `plugins/<name>/plugin.yaml`: `requires_env` names the credential, `kind: backend` +
  `provides_web_providers` means it needs a hosted service, and a self-hosted server (camofox)
  needs a URL plus a running Node server. These are unconfigured extras, not defects — the
  browser / browser-use / computer_use toolsets already work.
- **`browser-cdp`** is the one that flips with config alone. Its gate is
  `browser_exec_available() and get_cdp_override_raw()`, i.e. it needs `browser.cdp_url` (or
  `/browser connect`). Before setting it, confirm the endpoint is really CDP:
  `GET http://127.0.0.1:<port>/json/version` must return a `Browser` string. Then
  `hermes config set browser.cdp_url http://127.0.0.1:<port> --force` (never hand-edit
  `config.yaml`) and re-run the probe above — that is the verification, not a second doctor run.

## Verify a fix by re-probing the gate, not by re-running doctor

Quote the before/after of the ONE gate (`browser-cdp` absent → present). A full `hermes doctor`
is minutes of unrelated work and adds no evidence about the gate you changed.

## Pitfalls

- **`hermes doctor` inside `execute_code` can exceed the 300 s cell cap** and kills the kernel with
  no output. Either skip it and probe the specific gate, or launch it detached writing to a file
  under the scratch dir and read that file later.
- **A detached doctor showing a 0-byte log is buffering (rich writes on exit), not a failed
  start.** Check the PID (`tasklist /FI "PID eq <n>"`) before concluding it died; if you only need
  one section, use the direct probe instead of waiting out the buffer.
- **`state.db is large — enable sessions.auto_prune` never reads config.** It is emitted on size
  alone and prints even when `sessions.auto_prune: true`. Quote `hermes config get sessions` plus a
  `hermes sessions prune ... --dry-run` that returns "no sessions match" as the proof the
  automatic prune is already working; the bytes are live history. Maintenance detail:
  `references/state-db-maintenance.md`.
- **npm "N moderate vulnerabilities" on the root package** is an upstream lockfile issue — the
  doctor text itself says a local fix does not persist. Report it as upstream; do not
  `npm audit fix` into a staged install tree.
- **Optional packages (`python-telegram-bot` etc.) are only worth installing when the platform
  token is configured.** With `TELEGRAM_BOT_TOKEN` commented out, installing the package changes
  nothing but the warning line.
