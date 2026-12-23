# Is VS Code dead, crashed, or just reconnecting?

Use this when the CDP listener stops answering and all panels vanish together. The order matters: a
relaunch destroys in-flight sessions, so establish WHAT happened before killing anything.

## 1. Is there a process and a listener?

```bash
tasklist | grep -i code.exe | wc -l          # tasklist /FI syntax mangles in MSYS bash; plain grep is safer
netstat -ano | grep ":9333" | grep LISTENING
```

- **No `Code.exe` at all** → the window is closed. Panels are gone; a relaunch is required and nothing is
  lost that was not already gone.
- **Processes present, no listener** → the window exists without a debug port. It was started without
  `--remote-debugging-port`, so it is not controllable until relaunched.
- **Listener present but `/json/list` shows a `◔` in the window title** → the remote is still connecting.
  Wait; do not touch it.

### A listening port is NOT proof of CDP — check the argv

Do not infer controllability from `Get-NetTCPConnection` alone. A `Code.exe` can hold many listening
ports that are **not** Chromium CDP, and probing them wastes a full round of false diagnoses:

| what you see | what it actually is |
|---|---|
| `/json/version` returns nothing (connection timed out, 0 bytes) | not a CDP listener |
| `/json/version` returns **404** | something is listening but it is not CDP either |
| ports like 80 / 3306 / 4000-4003 / 5173 held by a `Code.exe` | **Remote-SSH port forwarding**, not a debug port |
| `--experimental-network-inspection --inspect-port=0` | the **Node** inspector, a different protocol |

Decide from the command line, which is authoritative:

```bash
powershell -NoProfile -Command "Get-CimInstance Win32_Process -Filter \"Name='Code.exe'\" | Select-Object ProcessId,CommandLine | Format-List" \
  | grep -iE 'ProcessId|remote-debugging'
```

**No `--remote-debugging-port` in any `Code.exe` argv means CDP is unavailable, full stop** — no probe
will find it and no amount of retrying helps. The only fix is a relaunch with the flag (see §5). Report
that plainly rather than continuing to probe ports.

Corollary: when the user says the window is running and your probe says otherwise, believe the user and
re-read the argv. `tasklist /FI` and `taskkill //IM` are both mangled by MSYS argument rewriting and
produce `Invalid argument/option` or an empty list — an empty list from a mangled command looks exactly
like "no processes". Use PowerShell `Get-Process`, never the `/FI` form.

## 2. Crash or clean exit? Read Crashpad

```bash
ls -lt "$HOME/AppData/Roaming/Code/Crashpad/reports" | head -3
```

A genuine crash writes a `.dmp` at the moment of failure. **If the newest dump is days old, the process
did not crash** — report a clean exit and keep looking. Do not tell the user it crashed on the strength of
a closed window.

## 3. What the logs say

Each launch creates a directory under `%APPDATA%/Code/logs/<YYYYMMDDTHHMMSS>/`.

```bash
cd "$HOME/AppData/Roaming/Code/logs" && ls -1dt 2*/ | head -5
tail -30 <dir>/main.log
```

Strings worth grepping for:

| In `main.log` | Meaning |
|---|---|
| `Extension host with pid N exited with code: 0` | clean extension-host exit — this is what kills every webview panel |
| `update#setState downloaded` then `ready` | an update is staged; the window shows an `Update` button and a restart applies it |
| `[AgentHost:stderr]` deprecation noise | harmless |

`cli.log` in the same directory records the **argv of that launch**. `"list-extensions":true` means some
tooling ran `code --list-extensions` — each such call spawns an instance and an extension host that then
exits. Several of those in a few minutes is a churn source, not a crash.

## 4. Remote-specific failure

`Could not establish connection to "<host>"` has two distinct causes — separate them before acting:

```bash
"/c/Windows/System32/OpenSSH/ssh.exe" -G <alias> | grep -iE "^(hostname|user|port) "
ping -n 1 -w 1500 <alias>
```

- `spawn EPERM` → the packaged `ssh.exe` on PATH; fix with the `remote.SSH.path` setting (see SKILL.md).
- `Could not resolve hostname` / `OfflineError` → DNS, not VS Code. The alias usually maps to an
  `.local`/mDNS name that only resolves while that network is up; a window started by the vendor's own
  launcher (e.g. NVIDIA Sync) can hold a working connection that a hand launch cannot reproduce.

## 5. Relaunch cleanly

`taskkill //F //IM Code.exe` fails in bash with `Invalid argument/option - '//F'`. Use PowerShell:

```bash
powershell -NoProfile -Command "Get-Process Code -ErrorAction SilentlyContinue | Stop-Process -Force"
```

Then run the launch script and **poll for the listener** rather than sleeping a fixed time — the listener
arrived ~35 s after launch on a healthy run:

```bash
for i in $(seq 1 18); do sleep 5; netstat -ano | grep -q ":9333 .*LISTENING" && break; done
curl -s -m 8 http://127.0.0.1:9333/json/version | head -3
```

Expect `Chrome/<v> … Electron/<v>` in the User-Agent. Then wait for **webviews** to reappear — a restored
workspace comes back with `webviews=0` for several seconds while the remote extension host attaches, and
panels return without any action from you.

## 6. Keep the monitor alive across the outage

The keeper that nudges panels is itself a casualty of both failure modes above. After any rebuild of the
interpreter or relaunch of the window, run it once by hand and read its log — a keeper whose import or
connection failed writes `FATAL:` and then looks identical to a keeper that had nothing to do.

```bash
cd ~/AppData/Local/hermes/scripts && python panel_keeper.py
tail -6 panel_keeper.log
```

If it reports `websocket-client not importable`, install it **into the interpreter the scheduler uses**
(`python -m pip install websocket-client`) and re-run — the kernel and the cron job do not necessarily
share a venv with your shell.

## 7. The remote side of a Remote-SSH window

A connected window can still feel dead because the remote host is saturated or out of file watches. Measure
there before changing any editor setting.

```bash
# watches actually in use vs the ceiling
for d in /proc/[0-9]*/fdinfo; do for f in $d/*; do grep -c "^inotify wd:" "$f" 2>/dev/null; done; done | awk '{s+=$1} END{print s}'
cat /proc/sys/fs/inotify/max_user_watches /proc/sys/fs/inotify/max_user_instances
free -m; uptime; vmstat 1 3
```

Then budget the tree, not the file you are editing:

```bash
find . -type f 2>/dev/null | wc -l
for d in .worktrees .venv .kilo .git; do printf '%s ' "$d"; find "$d" -type f 2>/dev/null | wc -l; done
```

If the generated directories are ~90% of the count, the ceiling is the story: excludes shrink what the watcher
was asked to skip, they do not change a 65k cap against a 850k tree. The two real levers are
`fs.inotify.max_user_watches` (needs root) and opening a smaller root.

### Orphaned extension hosts

```bash
ps -eo pid,ppid,etime,rss,args --sort=-rss | grep -E 'extensionHost|server.bundle.js|type=extensionHost' | head
for p in $(pgrep -f server.bundle.js); do tr '\0' '\n' < /proc/$p/cmdline | grep -E 'clientProcessId'; done
```

More than one host for a single window means earlier reloads were never reaped. Cross-check each language
server's `--clientProcessId` against a live process before killing: a `server.bundle.js` whose client is gone
is a pure leak, while killing the live window's server is only a respawn. Removing three stale hosts plus one
4.37 GB child took watches from 65,399 to 1,075 and freed 7.2 GB on a 121 GB box.

### Settings precedence for exclusion lists

- `files.watcherExclude`, `files.exclude`, `search.exclude` are **objects** and merge per key across User →
  Machine → workspace. `files.watcherExclude` does not inherit `files.exclude`.
- `python.analysis.exclude` is an **array** and is replaced whole by the highest-precedence scope. A workspace
  file listing its own globs therefore erases the User-level ones — the usual reason "my excludes do nothing".
- `~/.vscode-server/data/Machine/settings.json` is frequently `{}` on a host nobody configured, so an empty
  Machine file proves nothing about the User file on the same host. Read all three before diagnosing.
- Confirm the effect with the watch count above after a reload, not by re-reading YAML.

## Why a healthy host still feels slow (and which settings actually help)

Order these by evidence, not by popularity. Two of them are usually the whole story.

- **Stop extension auto-update before investigating anything else.** `code: 0` / `SIGTERM` exits with a
  Crashpad dump days old are reloads, and a remote extension update forces an extension-host restart. On a
  box with 25 extensions and several AI clients shipping weekly, `extensions.autoUpdate: false`,
  `extensions.autoCheckUpdates: false`, `update.mode: "manual"` removes a whole class of mid-session restarts.
- **The extension-host heap cannot be raised.** It is fixed at build time (~4 GB, pointer-compressed);
  `NODE_OPTIONS`, `--max-old-space-size` and `--max-memory` are inert for it, so `maxTsServerMemory: 8192` is
  silently clamped near 4096. Only servers that can be started as their own node process get a real heap:
  Pylance via `python.analysis.nodeExecutable` (+ `nodeArguments: ["--max-old-space-size=8192"]`, user scope
  only, needs a node ON the remote) and tsserver via `typescript.tsserver.nodePath`. With ten agents in one
  ~4 GB process, the lever is fewer agents per profile, not a bigger heap.
- **Ripgrep follows symlinks by default.** `search.followSymlinks: false` plus `search.ripgrep.maxThreads: 4`
  stops one search in a worktree farm from walking duplicated trees on every core.
- **Turn off repository rediscovery on worktree farms.** `git.openRepositoryInParentFolders: "never"`,
  `git.detectSubmodules: false`, `git.scanRepositories: []`, `git.repositoryScanMaxDepth: 1`.
- **Profile only after reaping.** `code -s` (per-process CPU/RSS), Command Palette → `Developer: Show Running
  Extensions` (activation times, plus the extension-host CPU profile), `code -p` / `Developer: Startup
  Performance`. Profiling a stale host tells you about a process nobody is using.
- **A 2 GB language server on a 121 GB box is not the problem.** Once the analysis excludes are correct,
  Pylance plates at roughly its site-packages baseline (~2.2 GB); the multi-GB figures belong to the
  unscoped scan. Check `python.analysis.exclude` before blaming Pylance, and check load average before
  blaming the editor — three python scans at 150% CPU will make a healthy window feel dead.

