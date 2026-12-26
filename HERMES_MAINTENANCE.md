# Hermes maintenance & diagnostics

Two scripts, no dependencies, no secrets, nothing destructive by default.

| File | What it does | Runtime |
| --- | --- | --- |
| `maintenance/health_snapshot.py` | Read-only snapshot: store size, WAL, session/message counts, largest sessions, today's mutex/lock/timeout warnings, bounded `cache/scratch` size. Writes `.json` + `.md`. | ~10 s |
| `maintenance/hermes_maintenance.ps1` | Archives machine sessions by tier, optionally prunes, runs `sessions optimize` (pausing the gateway guard first), then takes a snapshot. | 1–5 min |

```
hermesm health                       # fast read-only snapshot
hermesm maintenance --dry-run        # show what would be archived
hermesm maintenance                  # archive only (nothing deleted)
hermesm maintenance --stop-gateway   # also optimize (brief gateway restart)
hermesm maintenance --purge-days 60 --stop-gateway   # delete archived machine rows >60d
```

Scheduled task `Hermes_Maintenance` runs the script weekly (Sun 04:00) with `-StopGateway`.

## Why tiers by source (measured, 2026-12-10)

| source | sessions | messages | older than 7 d |
| --- | --- | --- | --- |
| cron | 3,109 | 145,755 | 11 |
| subagent | 1,504 | 43,773 | 0 |
| kanban | 631 | 56,222 | 0 |
| human (local/gui/cli/api/whatsapp/a2a) | 56 | 4,963 | 18 |

86 % of sessions and 59 % of messages were machine sessions; only **29 sessions were older
than 7 days**. A flat ">7 d" rule archives almost nothing, so the tiers are:
cron/subagent > 2 d, kanban > 3 d, everything else > 7 d. Result on this host:
**5,337 → 1,205 visible sessions (4,140 archived)** in ~90 s.

Archiving is a soft-hide: rows stay in `state.db`, so **archive does not shrink the
database** (2,137.3 MB → 2,135.8 MB, i.e. 1.5 MB from the FTS merge). Only `--purge-days`
deletes rows, and only machine sources. Deleting > 7 d machine rows today would free
0.6 MB — the store is dominated by *recent* (2–7 day) chatter, not old sessions.

## Splitting an oversized session (`hermesm split`)

Compression is the right mechanism, but it only runs **on a turn**
(`compression.idle_compact_after_seconds`, `turn_context_compaction`), and this build rejects
scripts from resuming a session at all:

```
$ hermes --resume <id> -z "reply with exactly: ok"
Error: invalid_params          # reproduced on a 30-message session
```

So `hermesm split <session-id> [--tail N]` does it without resuming: it reads a head+tail digest
(6,025 chars at the default `--tail 20`), opens a **new** session seeded with that digest, renames
it `<title> — continued <date>`, then archives the original. Measured on the three worst sessions:

| original | messages | continuation | messages |
| --- | --- | --- | --- |
| Bot Chat | 14,069 | `local-39dda231…` | 2 |
| Re-dispatch failed units annualization test task | 13,435 | `local-761fa068…` | 2 |
| Hello response | 10,196 | `local-97479e90…` | 2 |

Visible sessions over 10 k messages went from 3 to **0**. The originals keep every row
(`archived=1`) and are also exported to `backups/oversize-<date>/` before the split. What the
continuation loses is the middle of the transcript — it carries the opening request plus the last
N messages, not a semantic summary of everything; the original is one `hermesm restore` away.

## Diagnosing a stalled chat (`hermesm stalls`)

A chat that hangs is usually **not** the model: it is `state.db`'s single in-process writer
mutex. Measured on this machine 2026-12-10 (99 hold events in 4 hours):

| read path that held the writer mutex | events | longest hold |
| --- | --- | --- |
| `_store/todo:get_latest_todo_result` | 10 | 153.0 s |
| `_store/usage:prompt_cache_generation` | 22 | 144.6 s |
| `gateway/hosted_rooms:...owned_rooms` | 11 | 146.6 s |
| `sqlite/_holder:StoreHolder.list_meta_prefix` | 16 | 48.9 s |
| `housekeeping/_settled_results:compact_settled_results` | 4 | 46.9 s |

Those are *reads* that return in milliseconds when run directly (`0.003 s` for a full scan
across a 1,537-message lineage), so the duration is lock scope, not query cost. Why a read
takes the write lock at all is in `persistence/sqlite/_holder.py`: a reader that cannot get
one of the read pool's connections **degrades to the writer lock**. The pool is
`_READ_POOL_MAX = 8` per `state.db` (hard-coded, no env override) with a 0.5 s wait, and the
shipped `max_concurrent_sessions` is often larger than that — here 16 sessions against 8
permits, with `peak_in_use=7/8` right before the stalls.

The fix that worked locally: set `max_concurrent_sessions` to about half the pool (16 -> 5 on
this machine). Afterwards: `peak_in_use=3/8`, `waits=0`, no mutex warnings. Restarting the
gateway also checkpointed a 64 MB WAL to 0.7 MB, which removes a second source of slow reads.

`hermesm stalls [--minutes N]` reports exactly this, read-only:

- every `held for` event in the window, grouped by caller, with the longest hold;
- the write paths that gave up waiting (the user-visible "hung chat");
- blocked turns: admissions fenced `unknown` (doctor's "input whose outcome was lost"),
  which stop a session from running at all — the report prints the `hermes sessions discard`
  command for each, because a blocked chat looks identical to a slow one from the UI;
- configured `max_concurrent_sessions` vs the pool ceiling, with headroom/deficit;
- observed pool peak, `state.db` and WAL size;
- a verdict naming the cause rather than listing symptoms.

Use it *before* restarting anything: the log evidence survives the restart, but a restart
checkpoints the WAL, so the WAL observation does not.

What the numbers mean for a user: a prompt is written to `state.db` under one writer, and the
admission has 20 s of patience (transcript writes 60 s). A hold longer than that refuses the
send with `storage_unavailable` and stores nothing; a prompt admitted while the FIFO is paused
(an `unknown` head after a restart) lives only in `session_admissions`, so the chat renders
nothing and the composer has already cleared. That silent-loss chain is written up, with this
host's numbers, in `UPSTREAM_ISSUES.md` section 12 and
https://github.com/NousResearch/hermes-agent/issues/157132.

## Diagnosing a stuck update (`hermesm update-doctor`)

Measured 2026-12-12 on this host: the Desktop's Update button sat on "Packaging the
desktop app" for 25+ minutes while the desktop app had already been built at 09:57.
The stall was the post-update step `windows_home_acl`
(`repair_windows_home_acl` -> `grant_tree_user_access`): it grants an ACE on **every**
entry under `HERMES_HOME`, prints nothing, and holds one core (3.7 GB RSS here).
Upstream: NousResearch/hermes-agent#143124. Killing it is not enough - the Desktop
re-enters the same walk at boot (`An update is finishing — Hermes will start
automatically when it completes…`) and the gateway never starts.

`hermesm update-doctor` reports, read-only:

- the last `stage:` line in `logs/desktop-update-handoff.log` and its age;
- the `.hermes-update-in-progress` marker, its run id and whether its pids are alive;
- every `source_completion.py` / `update_completion.py` child with age, CPU and RSS;
- a `py-spy dump` of that child, and an explicit verdict when the stack is the ACL walk;
- `install-stamp.json` vs `git rev-parse HEAD` (a mismatch means an owed tail that
  re-runs on the next launch).

`hermesm update-doctor --fix --yes` does what worked by hand: kill the hand-off tree,
park the marker plus the stale `.hermes-update-paused-gateways*.json` in
`stale-update-<timestamp>/`, close the Desktop, run
`hermes_cli/source_completion.py --finish-update` with
`HERMES_SKIP_WINDOWS_ACL_REPAIR=1` (one run only), then relaunch. It finished in ~90 s
here because the three products were already current.

## PM update failures on Windows

`hermes pm update` fails on Windows with `Access is denied` (WinError 5) when a tool
directory has files locked by running processes. The PM install process uses atomic
renames (e.g., `git-2.56.1+1-win32-x64` → `.previous-git-2.56.1+1-win32-x64`) which
Windows rejects if any file in the directory is open/locked.

**Typical cause:** Background Python processes (subagents, cron jobs, COMS scripts) from
`%LOCALAPPDATA%\hermes\tools\python-*` or other tool directories.

**Recovery steps:**
1. Identify locked processes: `Get-Process -Name python -ErrorAction SilentlyContinue`
2. Terminate processes holding tool locks (if safe to do so)
3. Run `hermes pm gc` to clean up orphaned tool installations
4. Move stale update markers: `Move-Item .hermes-update-* stale-update-<timestamp>/`
5. Retry `hermes pm update`

**See GitHub issue #171462 for upstream tracking.**

## Checking PM tool integrity (`hermesm pm-doctor`)

`hermesm pm-doctor` (menu: "Run hermes pm doctor") runs `hermes pm doctor`: it re-hashes every
installed entry in `%LOCALAPPDATA%\hermes\tools` and compares it with the digest recorded in
`tools/facts.json`. Print lines are `✓` (matches), `✗` (mismatch or verification failure),
`?` (optional tool not installed) and `-` (not applicable on this platform). Read-only;
`hermesm pm-doctor --repair` forwards `--repair`, which only removes corrupt **uv cache**
entries (installed tools are never deleted). Takes ~20 s here.

Known warning on this host (2026-12-26): `✗ git: realized bytes do not match recorded digest`.
The recorded digest is `2d29963103635e...` for `git-2.56.1+1-win32-x64`; the realized digest is
`266a1c2edc40d76c...`. Exactly two files have mtimes after the 2026-10-26 install:
`etc/hosts` (rewritten 2026-12-23, contains a Tailscale MagicDNS section) and `etc/mtab`
(rewritten 2026-12-25 22:47 during an update, body `!<symlink>/proc/mounts`). `pm/store.py`
`_tree_digest()` hashes every regular file's bytes, so the runtime regeneration breaks the match
and `hermes pm doctor` stays red until git is reinstalled. `hermes pm install --tools-only` and
`hermes pm repair` do not re-fetch an entry whose recorded facts are still current, so they do
not clear it. Removing the two files brings no guarantee either: the digest without them
(`0ebc139a2e188c95...`) still differs from the recorded one (the store also holds five
`!<symlink>` placeholder files: `etc/mtab`, `usr/bin/cygcheck.exe`, `usr/bin/msys-2.0.dll`,
`usr/bin/profiler.exe`, `usr/bin/strace.exe`).

## Swapping a conversation's model while the gateway is stopped (`hermesm swap-model`)

`hermesm swap-model` (menu: "Swap model for recent conversation(s)") changes the model a
recent conversation resumes on. It reads the recently active sessions from the routing index
(`gateway_routing` in `state.db`, the primary copy; `sessions/sessions.json` is a legacy
mirror) and writes the same `model_override` (`model`, `provider`, `base_url`) that the
gateway's `/model` command writes, so the override survives restarts and outranks
`config.yaml`'s `model.default`.

Why it stops the gateway: the running gateway keeps the routing index in memory and rewrites
it, so a swap written underneath it is lost. The command offers to stop the gateway first
(`hermes gateway stop`, waits for port 8642 to close) and offers to start it again after.

Usage:

```
hermesm swap-model                       # grid picker (Windows Out-GridView) or console
hermesm swap-model --list               # list recent conversations + current override
hermesm swap-model --sessions <id>,<id> --model <number|provider/model|model> --dry-run
hermesm swap-model --restore "<logs/model-swap-backup-...json>"
```

Details:

- Model choices come from `config.yaml`: every `providers:` entry's models (custom endpoints
  as `custom:<name>` from their `api`/`base_url`, built-ins such as `nous` or `ollama` bare),
  plus `model.default`. You can also type any model id; unknown ids keep the default
  provider and its configured `base_url`.
- Each write first saves the old rows to `logs/model-swap-backup-<ts>.json`; `--restore`
  puts them back (gateway stopped for that too).
- A session with no routing entry (never routed through the gateway) cannot receive a
  persisted override; it uses `model.default` when resumed.
- `--gui` forces the PowerShell grid window, `--no-gui` the console, `-y` skips the prompts.

## Disk report and safe prunes (`hermesm disk`)

Sizes measured 2026-12-12 (about 24 GB total): `cache/scratch` 10.4 GB, `tools` 3.2 GB
(three Chromium builds, two git builds), `installs` 2.2 GB, `browser-profile` 1.6 GB,
`hermes-agent/node_modules` 1.3 GB, `backups` 623 MB, `state.db` 861 MB.

`hermesm disk` walks those trees under a **time budget** (default 90 s) and marks a row
`partial` when the budget ran out, because a full walk of this home takes minutes and is
itself the symptom. File counts are printed next to sizes: the entry count is what makes
the next update's ACL walk slow, not the bytes.

- `--prune-scratch N`: lists `cache/scratch` children whose newest file is older than N
  days. Deletes only with `--apply`, and only inside `cache/scratch`.
- `--pm-gc`: runs Hermes' own `hermes pm gc`. Measured here: 3,186 MB -> 1,924 MB by
  dropping `chromium-1208`, `chromium-1248`, `cua-driver-0.21.0`, `git-2.53.0` and
  `npm-12.0.2`.
- Nothing else is deleted. `backups/` holds recovery points; `node_modules` is needed for
  the next product build.

On 2026-12-12 every `cache/scratch` child was 0-2 days old, so nothing qualified at a
3-day window - an age threshold must come from the operator, not from this script.

## What this does not fix

- `sessions optimize` reclaims almost nothing while there is no free-page slack (4 KB free
  in a 2.1 GB store). Optimize pays off after a prune, not before.
- Resume latency is driven by *individual* huge human sessions (14,069 / 13,435 / 10,196
  messages). Archive does not shrink those rows. The structural fix is vendor-side
  (see `UPSTREAM_ISSUES.md`); locally the mitigation is fixing the compression window
  so sessions stop growing that large:

  ```
  hermes config get model.context_length     # was 1048576, now 163840
  hermes config set model.context_length 163840
  ```

  With `compression.threshold: 0.65` that moves the summarise trigger from ~681 k tokens
  (never reached) to ~106 k tokens. Requires a gateway restart.
- `cache/scratch` was 68.5 GB / 2 M files when sampled with a 10 s cap (105.3 GB with a
  full walk). It is outside every pruner and is the reason `hermes doctor` takes 5 minutes.

## Notes / gotchas learned the hard way

- `hermes gateway stop` refuses while cron sessions are live; use `--yes`.
- `\Hermes_Gateway_Guard` respawns the gateway within seconds and re-claims `state.db`, so
  `sessions optimize` cannot win the race unless the guard task is paused first (the
  script does this and re-enables it in a `finally`).
- `hermes sessions export` refuses sessions over 20,000 messages, which are exactly the
  ones worth backing up before a prune. Export them per-session, or don't prune.
- Session timestamps are epoch floats (`started_at`), not ISO strings — comparing them to
  `date('now','-7 day')` silently matches everything.
- A `hermes -z` run is stored as `source='oneshot'`, which `sessions list` and the desktop list
  filter out by default, and it gets no title. A continuation has to be rewritten to
  `source='local'` with a title or it is invisible next to the chat it continues.
- `sessions.title` is UNIQUE and `sessions rename` silently no-ops on a one-shot session, so the
  title is written directly, with a short id suffix to survive a re-split.
- `hermes --resume <id> -z` is rejected by this build (`invalid_params`) even for a 30-message
  session, which is why `hermesm split` seeds a new session instead of compacting the old one.

## pi model health and dead-model archiving (`pi_model_health.py`)

pi keeps its catalogue in `~/.pi/agent/models-store.json`; each model row has `status`
(`live` / `archived` / absent = never probed), `enabled` and `archiveReason`. `pi --list-models`
prints archived rows too, so it is a catalogue, not a health check. `pi_model_health.py`
reads the statuses and live-probes one model per provider.

**The methodology (why not just "archive what fails"):**

1. **429 / rate-limit is never death.** Free tiers reset; a rate-limited model is sleeping.
   The store's own reason string proves the trap: `"... (401 auth / 402 insufficient balance /
   rate limited 0 quota)"` lumps three outcomes together and only the first two are permanent.
2. **Archive only on auth/balance failures:** HTTP 401, 402, 403 (incl. 403 "Key limit exceeded").
   These do not heal without the user rotating or raising a key.
3. **Check the provider's own budget before blaming the model.** Where a balance
   endpoint exists (openrouter `/api/v1/key`, deepseek `/user/balance`), a remaining
   budget of 0 excludes the provider even if the probe was ambiguous: openrouter's
   403 here was `$0.00 of $0.00 used; does not reset` - a per-key limit of zero, not a
   transient. Providers that publish no balance report `UNKNOWN`, never `0`.
3. **A model with no status was never probed** - probe before judging it.
4. **Probe one model per provider, 1 token, 20 s.** A provider is a unit for auth: one 401 means
   the key is dead for all of its models.
5. **The `model` field of the response is provenance, not the request string** - log what served.
6. **Catalogue size is not capacity.** openrouter listed 543 models and had zero budget;
   subq listed 2 with no key. Judge a provider by a probe plus its budget, not its row count.

Measured 2026-12-16: `nvidia`, `apinex`, `inception` LIVE (200); `deepseek`, `kimi-coding` DEAD
(401 invalid key); `openrouter` 403 "Key limit exceeded (total limit) $0.00 of $0.00"; `mistral`
not probeable (its own `mistral-conversations` API shape); `subq` no key in env.

```
python pi_model_health.py                     # status summary, read-only
python pi_model_health.py --probe             # + 1-token live call per provider
python pi_model_health.py --probe --archive-dead            # dry run
python pi_model_health.py --probe --archive-dead --apply    # write (timestamped .bak)
python pi_model_health.py --freellm           # FreeLLMAPI wiring notes
```

Archiving marks rows `status=archived, enabled=false` and writes an `archiveReason` with the
HTTP code and timestamp; the file is rewritten atomically and a `.bak-pihealth-<stamp>` is kept.

### FreeLLMAPI: import the router, not its catalogue

`:31415` advertises ~740 ids that churn daily and only ~21 % answer. Do **not** import that
catalogue into pi. Wire only the stable router aliases in `~/.pi/agent/models.json`:
`auto` (active routing profile) and `auto:fast` (speed-first) - both verified 200 on
2026-12-16. A pinned concrete id gets no failover and dies with its backend; the aliases
fail over across the whole chain. Giant context, if ever needed, is `auto:giant context`
(the profile name is case- and space-sensitive).
