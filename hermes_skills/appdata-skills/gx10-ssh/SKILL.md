---
name: gx10-ssh
description: Correct, confirmed SSH access to the gx10 Linux host (192.168.2.52) and the shared data / databases on it. Use whenever you need to reach gx10, read a SQLite DB on it, or copy files to/from it. Prevents the recurring wrong-user/wrong-IP failures (zerou@.52, .32, eaguiar2015@.32).
---

# gx10 SSH + DB access (confirmed recipe)

This is the ONE correct way to reach the gx10 Linux box. Everything else wastes time. Do not guess users/addresses.

## The facts (verified)

| Thing | Value |
|---|---|
| Linux host | `192.168.2.52` (hostname `gx10-c9b9`, Ubuntu aarch64) |
| Correct user | `eaguiar2015` |
| Working direct | `ssh eaguiar2015@192.168.2.52` |
| Host alias | `eltonsgx10` (from NVIDIA Sync config, user `eaguiar2015`, IdentityFile `nvsync.key`) |
| GHA tracker DB | `/home/eaguiar2015/findtorontoevents_antigravity.ca/reports/gha_tracker/gha_job_tracker.sqlite3` |
| quan_engine DB | `/home/eaguiar2015/findtorontoevents_antigravity.ca/quan_engine/data/quan_engine.db` |

## TRAPS (never do these)

- ❌ `zerou@192.168.2.52` — Permission denied (publickey,password). Wrong user.
- ❌ `192.168.2.32` — that is THIS Windows desktop (hostname DESKTOP-081G9OH), NOT the Linux box. Any path like `/home/eaguiar2015/...` does not exist there.
- ❌ `eaguiar2015@192.168.2.32` — same trap; .32 is Windows.
- ❌ Passing `-i C:/Users/zerou/AppData/Local/NVIDIA Corporation/Sync/config/nvsync.key` through a `shell=True` command — the space in `NVIDIA Corporation` splits the argument, so ssh sees `corporation/sync/config/nvsync.key` as the host and fails with `Could not resolve hostname corporation/sync/config/nvsync.key`. Use a subprocess arg LIST (no shell) so the path stays one item, or rely on the default key (plain `ssh eaguiar2015@192.168.2.52` works without `-i`).

## Restoring access from a Windows agent that "cannot connect"

Verified working 2026-12-09 from DESKTOP-081G9OH — three independent forms, all exit 0:

| Form | Command |
|---|---|
| git-bash/MSYS ssh (what `terminal` gets) | `ssh -o BatchMode=yes -o ConnectTimeout=10 eaguiar2015@192.168.2.52 "whoami; hostname"` |
| Windows native OpenSSH, config alias | `C:\Windows\System32\OpenSSH\ssh.exe linux-host "whoami"` |
| Explicit key (any ssh build) | `ssh -i C:\Users\zerou\.ssh\id_ed25519 eaguiar2015@192.168.2.52 echo OK` |

`~/.ssh/config` on this box already carries `Host linux-host` (HostName 192.168.2.52, User eaguiar2015,
IdentityFile ~/.ssh/id_ed25519, IdentitiesOnly, StrictHostKeyChecking accept-new) plus `Host eltonsgx10`
(nvsync.key). Server side: `/home/eaguiar2015/.ssh/authorized_keys` line 4 accepts that key — pubkey auth,
no password needed.

When another agent reports "cannot connect", it is almost always one of these, in order of likelihood:

1. **It never reached the host** — confirm `ping 192.168.2.52` (0% loss) first, so "SSH is down" is not a
   network claim.
2. **Wrong user/IP** — the classic trio in TRAPS below (`zerou@`, `.32`) answers Permission denied, which
   reads exactly like "ssh is broken".
3. **No `-o BatchMode=yes`** — an interactive agent session hangs on a password prompt instead of failing.
   Always pass it when probing from an automated run.
4. **`-i` path with a space** (`NVIDIA Corporation`) split by a shell — pass argv as a list, or use the alias.
5. **Two ssh binaries on PATH** — `shutil.which("ssh")` here resolves to the Hermes-packaged git ssh
   (`...\agent-payload\tools\git-...\usr\bin\ssh.EXE`), which works; `C:\Windows\System32\OpenSSH\ssh.exe`
   also works. If one build misbehaves, call the other by absolute path instead of debugging PATH.

Prove a session is live, not just that a command exited 0: run `whoami; hostname; uname -m` and require
`eaguiar2015 / gx10-c9b9 / aarch64` in the output before reporting access restored.

## Correct usage

### 1. Quick sanity check
```bash
ssh -o ConnectTimeout=10 -o BatchMode=yes -o StrictHostKeyChecking=no eaguiar2015@192.168.2.52 "whoami && hostname && uname -a"
```
Expect: `eaguiar2015`, `gx10-c9b9`, `Linux ... aarch64`.

### 1b. Run a multi-line python3 snippet on the host — pipe via stdin, never `-c "..."`
`ssh host "python3 -c '<code>'"` mangles newlines: `json.dumps(code)` produces literal `\n` that bash will not expand inside double quotes, and the host answers `SyntaxError: unexpected character after line continuation character`.
```python
cmd = ["ssh","-i",key,"eaguiar2015@gx10-c9b9.local","python3 -"]
subprocess.run(cmd, input=py_source, capture_output=True, text=True, timeout=300)
```
Print one JSON line at the end and `json.loads(r.stdout.strip().splitlines()[-1])` locally. Do not put `sys.exit_x = None`-style stray lines in the piped script — a NameError there discards the whole digest run.
**The entire stdin *is* the Python source.** Do not prepend a password/key as the first line then `sys.stdin.readline()` — CPython parses that line as code (`SyntaxError` on `$`/`#` in the secret) and the tool log can echo it. Embed secrets as `base64.b64decode("...").decode()` *inside* the script, or `ssh ... 'python3 -' < script.py` with no prefix bytes. Never print the decoded secret.

**`ssh host 'bash -s'` has the identical trap, and it fires on any secret you pipe in.** With `bash -s` the
entire stdin is the *script*, so `printf '%s\n' "$SECRET" | ssh host 'bash -s'` executes the secret as a shell
command (`$'G#I1P@0NF\r': command not found`) and echoes it into the tool log. Do not try to `read` it from the
top of the stream either — the reader runs after bash has already parsed that line.
The working pattern when a remote step needs a credential:

1. Write the secret to a scratch file **on this host** (never a path under the repo).
2. `scp -o BatchMode=yes <local> host:/tmp/.<name>` — argv list, no shell.
3. Remote reads it inside the script (`PW=$(cat /tmp/.x)`), does the work, then `rm -f` it.
4. Delete the local copy in the same block (`Path.unlink(missing_ok=True)`), and never print the value — print
   only the verdict (`RC`, `VERDICT=530`, a count).

Why a file and not an env var: `ssh host "PW=... cmd"` puts the secret in the remote `ps` listing, and
`subprocess.run(..., env=)` only reaches the *local* ssh client.

### 2. Read a DB over SSH (no quoting hell)
Use `ls` first to confirm the path, then `scp` the DB down and inspect locally:
```bash
ssh eaguiar2015@192.168.2.52 "ls -la /home/eaguiar2015/findtorontoevents_antigravity.ca/reports/gha_tracker/"
scp eaguiar2015@192.168.2.52:/home/eaguiar2015/findtorontoevents_antigravity.ca/reports/gha_tracker/gha_job_tracker.sqlite3 "C:\Users\zerou\diag\gha_job_tracker_LIVE.sqlite3"
```
Then inspect the local copy with local python/sqlite3 (avoids nested-quote errors over SSH).

### 3. Local read-only copy already on disk
- `C:\Users\zerou\diag\gha_job_tracker_LIVE.sqlite3` (live GHA tracker, pulled)
- Schema: `workflows`, `runs`, `run_jobs`, `findings`, `meta`. 438 workflows / 3700 runs / 4203 jobs / 862 findings.

### 4. If using the host alias
```bash
ssh eltonsgx10 "whoami"
# (alias resolves to eaguiar2015@ gx10-c9b9.local with nvsync.key)
```

## Self-hosted GHA runners on gx10

| GitHub runner name | agentId | dir | user unit |
|---|---|---|---|
| gx10-arm64-linux | 25 | `~/runner-b` | `gx10-runner-b.service` |
| gx10-arm64-linux-2 | 26 | `~/runner-c` | `gx10-runner-c.service` |
| gx10-arm64-linux-3 | 36 | `~/gx10-runner-3` | `gx10-runner-3.service` |

**Verify the units exist before trusting this table** — `systemctl --user list-unit-files 'gx10-runner*'`.
If it lists nothing while runners answer on GitHub, the listeners are `run.sh` children started by
hand: they run, they take jobs, and they die with whatever session launched them. `ps -eo pid,cmd |
grep 'Runner.Listener run'` shows a listener whose parent is `run.sh` for each of them.

### Converting run.sh children to user units (no sudo needed)

GitHub's `svc.sh install` needs root, and `sudo -n true` fails on this box, so use user units —
`Linger=yes` is already set, so they survive logout and reboot.

```ini
# ~/.config/systemd/user/gx10-runner-c.service
[Unit]
Description=GitHub Actions runner (gx10-arm64-linux-2)
After=network-online.target
[Service]
Type=simple
WorkingDirectory=/home/eaguiar2015/runner-c
ExecStart=/home/eaguiar2015/runner-c/run.sh
Restart=always
RestartSec=10
KillMode=process
KillSignal=SIGTERM
TimeoutStopSec=60
[Install]
WantedBy=default.target
```

Do them **one at a time**: kill that dir's `Runner.Listener` pid, `systemctl --user daemon-reload`,
`systemctl --user enable --now <unit>`, confirm the runner is `online` in
`/repos/{o}/{r}/actions/runners`, then move to the next. Converting all three at once risks the pool
going to zero capacity on a typo.

### Proving the pool actually works (not just that a unit is active)

1. Dispatch a cheap read-only workflow that targets the pool (`gh workflow run ops-db-egress-probe.yml --ref main`).
2. Read `/repos/{o}/{r}/actions/runs/{id}/jobs` and quote `runner_name` — that is the only field that
   proves *which* machine executed it; a `success` conclusion alone proves nothing about the pool.
3. Crash-test the unit: `systemctl --user kill -s SIGKILL <unit>`, then check
   `systemctl --user show <unit> -p NRestarts -p MainPID` (a new MainPID and `NRestarts>=1` proves
   `Restart=always` works) and that the runner returns `online` within ~15 s.

### Why an online pool still looks idle

An online, idle runner is normal — the question is whether any workflow can land on it. Two populations, and only one of them is
wired to the box:

```bash
# how many workflows can actually target the pool
grep -rl 'runs-on: \[self-hosted, gx10\]' .github/workflows | wc -l
# how many go through the label variable instead, and does it exist?
grep -rl 'vars.ACTIONS_RUNNER_LABEL' .github/workflows | wc -l
gh variable list --repo <owner>/<repo> | grep -i RUNNER      # empty output = the lever is OFF
```

Measured on the current tree: **22 workflows hard-code `[self-hosted, gx10]`**, while **~246 read
`${{ vars.ACTIONS_RUNNER_LABEL || 'ubuntu-latest' }}`** — and that repository variable does not exist, so every one of them
runs on hosted runners. The YAML reads as "self-hosted ready" while the fleet is entirely in the cloud; that is why the pool
sits idle with no jobs queued.

- **A `||` default makes "unset" indistinguishable from "cloud".** Treat a green-looking `vars.X || 'ubuntu-latest'` as
  unproven until `gh variable list` shows `X`.
- **Do not flip it globally to "fix" idleness.** Pointing hundreds of x64-authored workflows at one aarch64 host saturates it
  and breaks anything with an x86 assumption. Introduce it per cohort (a label per wave, e.g. `gx10-slot-3`), prove one wave,
  then widen.
- **Capacity is a knob, not a constant.** `systemctl --user list-unit-files 'gx10-runner*'` shows every defined unit; the
  disabled ones are parked capacity, not breakage — `enable --now` adds a runner, and only after confirming the directory and
  agent id are still valid (`~/runner`, `./config.sh --version`).

### Traps

- The box is **aarch64** — the `linux-x64` runner tarball will not run; use `actions-runner-linux-arm64-*.tar.gz`.
- A runner directory can host exactly **one** listener. `~/actions-runner` is a retired agent (id 22,
  `gx10-arm64-native`) that is not in the registered pool — starting it collides rather than adding capacity.
- `ACTIONS_RUNNER_DEBUG` / `ACTIONS_STEP_DEBUG` belong in **`<runner-dir>/.env`** (that is the file the
  runner reads); there is no `journalctl -u actions.runner.*` here because those units never existed.
  Use `journalctl --user -u gx10-runner-b -n 50`.
- Workflows must target `runs-on: [self-hosted, gx10]` and match the label `gx10` (never a runner *name*
  like `gx10-arm64-linux-2` — that is not a label, so the job queues forever).
- `gx10-runner-4..10.service` units can exist with their directories already deleted; they flap
  auto-restart every 10 s and fill the journal. Disable them (`systemctl --user disable --now gx10-runner-{4..10}.service`).
- Proof of life without the GitHub API: the unit journal shows `√ Connected to GitHub` / `Listening for Jobs`
  (`journalctl --user -u gx10-runner-b -n 20`).

### One-shot fleet health probe (disk + inodes + runner processes)
When a card claims gx10 is degraded (disk full, runners offline), verify against the live host in one call instead of trusting the card:
```bash
ssh -o ConnectTimeout=12 -o StrictHostKeyChecking=no eaguiar2015@192.168.2.52 \
  "df -h | grep -vE 'tmpfs|udev'; echo ===INODES===; df -i / | tail -1; echo ===RUNNERS===; ps aux | grep -iE 'runner' | grep -v grep | head -10"
```
Interpret: root `Use%` well below 100 with GBs free + inode% ~9 means the disk claim is stale; three `Runner.Listener run` processes means the pool is up even if a card says half are offline. Probe before unblocking, closing, or re-spawning anything.


## Cross-OS command runners (Windows ↔ Linux) — quoting-free

Reaching the *other* OS over SSH is where quoting breaks; never hand-escape. Make the remote side never re-parse your text:

- **Windows → Linux:** pipe the command/script to the remote shell over stdin (`... | ssh <host> "bash -s"`). The far side executes the bytes; PowerShell never escapes them for it — multi-line, `$vars`, quotes, backticks survive untouched.
- **Linux → Windows:** base64 the PowerShell text as **UTF-16LE** and run `powershell -NoProfile -NonInteractive -EncodedCommand <b64>`. bash/cmd/PowerShell never see a single quote, dollar, or backslash. Prefix the payload with `$ProgressPreference='SilentlyContinue';` so stderr stays free of CLIXML progress noise.

Linux → Windows gotchas (verified):
- Authenticate with the host's intended Windows-side login key explicitly; the Linux default identity is not honored on Windows and returns `Permission denied (publickey…)`.
- The desktop user is an Administrator, so Windows OpenSSH honors the machine-wide admin authorized-keys file, not the per-user one — add the Linux public key there with correct ownership or pubkey auth fails.
- The remote default shell is git-bash, so `hostname` can error with a sethostname message — that is NOT an auth failure; use `cmd /c echo %COMPUTERNAME%` or `whoami`.
- A pushed `.sh` can arrive with CRLF and break its shebang (`/usr/bin/env: 'bash\r'`); push via base64 or normalize line endings.

## VS Code Remote-SSH to the Linux host (dropped connections / extension errors)
- A relaunch drop is the remote server auto-shutting down and racing the relaunch. **Do NOT "fix" it by setting `"remote.SSH.useLocalServer": false`** — in VS Code 1.149 / remote-ssh 0.128 that (together with `useExecServer=true`) makes `resolveAuthority` HANG for minutes and the remote server never starts (verified: 115s+ of `resolveAuthority ... waiting...`, 0 `server-main` procs; reverting to the default `true` spawned `server-main` in <15s). Keep the default `true` (or delete a stray `false` line) and reload. If the shutdown/relaunch race recurs, address it another way — leave `server-main` alone; never reach for `useLocalServer:false`.
- Extension errors like `Unknown JSON field: baseRefOid` mean the host's `gh` is stale; install a current user-local gh under `~/.local/bin` and prepend that dir to PATH in both shell profiles. The remote server starts a login shell, so after **Remote-SSH: Restart Server** it resolves the new one — verify with `bash -lc 'command -v gh; gh --version'`.
- Killing the host `server-main` process only tears down the server half; VS Code respawns it only when the client reconnects (a UI action), so it is not a full restart on its own.

## Data note
The GHA tracker DB is the single source of truth for GHA job findings. ~285 distinct jobs carry findings; 255 are defect-class (http_404, module_not_found, missing_file, timeout, ...), ~0 are pure-benign. Do not re-pull; use the local copy and coordinate on kanban.

## Trigger
Use this skill any time a task references gx10, a Linux peer, `192.168.2.52`, a SQLite DB on the Linux host, or "SSH to gx10".
