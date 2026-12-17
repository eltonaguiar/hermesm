# Hermes Agent — grouped upstream issue (to file with Nous Research)

One issue, not seven. Each item is marked **vendor fix** (only upstream can fix it) or
**local workaround** (shipped in this repo, would be unnecessary if upstream fixed it).
All numbers measured on one Windows 11 host, 2026-12-10, Hermes home `%LOCALAPPDATA%\hermes`,
SQLite 3.53.1.

**Summary for the ticket body:** the session store does three jobs at once — live working
set, permanent archive, search index — and every open conversation pays for all three. One
41 k-message session made a resume *read* take 2.5 s and hold the writer mutex for 56.8 s,
stretching turns to 484–523 s. The user-visible result is "Hermes is hung" and the only
recovery is deleting history.

## Filed 2026-12-10 (duplicate-checked first)

| Action | Where | Why that shape |
| --- | --- | --- |
| Grouped lifecycle issue | https://github.com/NousResearch/hermes-agent/issues/167717 | Covers archive-has-no-undo, `--resume` + `-z` → `invalid_params`, stale `message_count`, `optimize` never getting the store, streaming export — none of which were filed |
| Measured comment | https://github.com/NousResearch/hermes-agent/issues/162016#issuecomment-7601757214 | The 56.8 s writer-mutex hold belongs to the existing read-starves-writes report; filing it again would be a duplicate |
| 2026-12-12: stuck update, two comments | https://github.com/NousResearch/hermes-agent/issues/143124 | Elevated `windows_home_acl` walk: reproduced on v1.0.2 from the Desktop's Update button. First comment: evidence + recovery. Second: measured disk/home numbers and the prioritised asks for updater, doctor and UI |
| 2026-12-16: PM update file locking | https://github.com/NousResearch/hermes-agent/issues/171462 | `hermes pm update` fails on Windows with `Access is denied` (WinError 5) when tool directories have locked files |
| 2026-12-12: public repo | https://github.com/eltonaguiar/hermesm | Linked from #143124 so the scripts (`update_doctor.py`, `disk_report.py`, `stall_report.py`) can be read rather than re-described |
| 2026-12-12: writer-lock evidence | https://github.com/NousResearch/hermes-agent/issues/157132 | `_append_detached_result` holds the writer 230 s on an **824 MB** store (17 times in 4 h) while the read pool sits at 3/8. Comment adds the queue-invisibility chain instead of a new report |
| 2026-12-12: kernel memory | https://github.com/NousResearch/hermes-agent/issues/168779 | No byte cap exists and 49 kernel dirs leaked in a day; nothing similar in the tracker |
| 2026-12-12: idle CPU | https://github.com/NousResearch/hermes-agent/issues/168783 | py-spy proof that an idle gateway spends 24-29 % of a core on a 0.5 s watcher and two `state_meta` scans; no existing issue named a frame |
| 2026-12-17: jammed chats (unknown_execution) | https://github.com/NousResearch/hermes-agent/issues/169377 | Chats stay jammed: `unknown_execution` rows block queued input across restarts, no visibility or bulk discard. Names WhatsApp chat `20261210_162320_9b357b0e` among four blocked sessions. Evidence added 2026-12-17 (issuecomment-7811806781). Local workaround: `hermesm sessions discard <id> --yes`, `hermesm health` flags fenced sessions, `fix-whatsapp` checks and offers to discard them. |

Deliberately **not** filed again, to avoid spamming the tracker: writer-mutex contention (#162016),
compression-trigger semantics (#58745, #149138, #166412), doctor scratch on NTFS junctions (#156487).
Those issues get evidence added to them instead of a new report each.

## Priority table

| # | Finding | Impact | Effort | Owner |
| --- | --- | --- | --- | --- |
| 1 | A read holds the state.db writer mutex | High — the actual "unresponsive" symptom | Low (no migration) | **vendor** |
| 2 | `model.context_length` over-declared ⇒ compression never fires | High — root cause of 41 k-message sessions | Low (startup check) | **vendor** |
| 3 | `doctor` unbounded `cache/scratch` walk, no progress | High — 4.5 of a 5 m14s run; looks hung | Low | **vendor** |
| 4 | Every cron tick is its own session | Medium — 86 % of sessions, 59 % of messages are machine noise | Medium | **vendor** |
| 5 | `delete` → `discard` dead end; stale lease has no escape | Medium-high — needs gateway kill to recover | Low | **vendor** |
| 6 | Archive ≠ reclaim, and `optimize` needs a window it can't get | Medium — no supported way to shrink the store | Medium | **vendor** |
| 7 | 45 % of the DB is duplicated/derived bytes | Medium — disk, I/O, optimize time | High (migration) | **vendor** |
| 8 | `sessions export` refuses >20 k-message sessions | Medium — blocks backup-before-prune | Low (stream to disk) | **vendor** |

---

## 1. A read holds the state.db writer mutex (vendor fix, P0)

```
writer mutex unavailable ... held by thread 'asyncio_15' in
  .../conversation/_store/todo.py:get_latest_todo_result (held for 56.8s)
Session DB append_message failed: database is locked
  (in-process state.db writer mutex exceeded write patience)
response ready ... time=484.4s api_calls=12
```

`get_latest_todo_result` measured **2,529 ms** idle on a 41,265-message session (155 ms in
the removed-copies scan). It is a read path, yet it serialises behind the writer mutex, so
one resume starves every other session's writes.

**Ask:** reads never take the writer mutex; keep a materialised session-head row (last
message, todo, counts, tokens) updated at append time. No schema migration needed.

## 2. Over-declared `model.context_length` silently disables compression (vendor fix, P0)

Shipped config had `model.context_length: 1048576` with `compression.threshold: 0.65` ⇒
compression-with-summary fires at ~681 k tokens. deepseek-chat's real window is far smaller,
so on this host compression never fired and one session reached 41,265 messages.

**Ask:** validate the declared length against provider metadata at startup and warn when it
is >4× the adapter's advertised window. Local workaround applied here:
`hermes config set model.context_length 163840` (trigger moves to ~106 k tokens).

## 3. `doctor` blocks for minutes with no output (vendor fix, P1)

`scratch_dir_usage_bytes()` (`hermes_constants.py:1191`) is an unbounded `os.walk` over
`cache/scratch`: **214,248 dirs / 3,238,747 files / 105.3 GB** = **4.5 of the doctor's
5 m14s**. No time cap, no entry cap, no progress line, no caching. The last line printed is
`memories/ exists`, so it looks hung one section early.

**Ask:** print `measuring cache/scratch, 3.2M files — may take minutes` *before* the walk;
cap at ~60 s / 500 k entries and report `≥ N GB (scan capped)`; cache the figure in
`state_meta`; add `--quick`. Local workaround: `hermesm health` (10 s, bounded, reports
`capped` honestly).

## 4. Every cron tick is its own session (vendor fix, P1)

| source | sessions | messages |
| --- | --- | --- |
| cron (every 10–15 min) | 3,109 | 145,755 |
| subagent children | 1,504 | 43,773 |
| kanban | 631 | 56,222 |
| human | 56 | 4,963 |

A `hermes-coms-hub-10m` job creates a new persisted, listed, resumable session on every
tick. 86 % of sessions and 59 % of messages are machine-generated, and they are what fills
the open list and the store. Only **29 sessions were older than 7 days**, so age-based
retention can't help.

**Ask:** coalesce per-job runs into one session per job (or mark machine runs ephemeral so
they are not listed/resumable by default). Local workaround: tiered archive by source
(cron/subagent > 2 d) — 5,337 → 1,205 visible sessions.

## 5. `delete` → `discard` dead end, and no way to break a stale lease (vendor fix, P1)

```
delete:  Cannot delete session 'X': a turn was lost across a gateway restart.
         Acknowledge it first with: hermes sessions discard X
discard: Nothing to discard: session X has no unknown admission.
delete:  Cannot delete session 'X': it has a queued or running turn.
```

Two definitions of "lost turn" in adjacent commands. Separately, a lease whose holder PID is
already dead but whose `expires_at` is in the future survives `_write_guards_reject`, and
`sessions delete` has no `--force` / `--break-stale-lease`. Recovery required stopping the
gateway *and* pausing `\Hermes_Gateway_Guard`, which respawned it within ~30 s and re-claimed
the session.

## 6. Archive is not reclaim, and `optimize` can never get the store (vendor fix, P2)

- `sessions archive` is a soft-hide: 4,140 sessions archived changed the store by
  **1.5 MB** (2,137.3 → 2,135.8 MB). Users expect archiving to free space.
- `sessions optimize` needs every writer stopped. `\Hermes_Gateway_Guard` restarts the
  gateway within seconds and re-claims `state.db`, so the documented sequence
  (`gateway stop` → `optimize`) fails unless you first disable the guard task — and
  `gateway stop` itself refuses without `--yes` while cron sessions are live.
- Pruning archived machine rows > 7 d would free **0.6 MB**, because the store is dominated
  by *recent* (2–7 day) chatter. There is no supported "shrink to N GB" operation.

**Ask:** an offline `optimize` that acquires an exclusive lease and fences the guard, plus a
message that distinguishes hide from delete (`archived 4,140 sessions; database unchanged —
run prune to reclaim`).

## 7. 45 % of the store is duplicated or derived (vendor fix, P2)

Over 317,736 messages, 2,132 MB total:

| column | bytes |
| --- | --- |
| `content` | 520.3 MB |
| `tool_calls` | 168.2 MB |
| `reasoning` + `reasoning_content` (identical text) | 114.6 + 114.4 MB |
| `reasoning_details`, `tool_call_uids`, `api_content`, `display_metadata` | 36.0 MB |
| FTS5 `messages_fts_data` | 210.2 MB |
| trigram FTS `messages_fts_trigram_data` | 89.2 MB |

Tool results are 159,348 rows / 408 MB (avg 2.7 KB) — half of all rows. `reasoning` and
`reasoning_content` are the same payload twice; `api_content` re-encodes `content`.

**Ask:** one canonical text column + wire-shape view; content-addressed blob store for tool
payloads with a ~300-char preview; trigram FTS opt-in and `ATTACH`ed.

## 8. `sessions export` refuses the sessions worth saving (vendor fix, P2)

```
Session 'X' has more than 20,000 exportable messages; the JSONL backup is
built in memory and capped per session.
```

The suggested workaround is `sessions.max_export_messages: 0`, i.e. remove the OOM guard.
This blocks "back up before prune" exactly where it matters (I dumped 472 MB with a custom
script instead). **Ask:** stream JSONL to disk.

## 9. `sessions archive` has no undo (vendor fix, P1)

No `--undo`, no `unarchive` subcommand, and `sessions list` has no `--include-archived`, so hiding
a session from the CLI is a one-way trip. The flags are plain columns, so recovery means a manual
`UPDATE sessions SET archived=0` against a live store — shipped locally as `hermesm restore`.

**Ask:** `sessions unarchive <id…>` and `list --include-archived` (prune already accepts it).

## 10. `--resume` plus a one-shot prompt is rejected (vendor fix, P1)

```
$ hermes --resume <id> -z "reply with exactly: ok"
Error: invalid_params
```

Reproduced on a **30-message** session, so it is not size or transcript related, and nothing about
it reaches `logs/errors.log` — the CLI prints it alone. This removes the only scriptable way to run
a turn in an existing session, and idle compaction only fires **on a turn**, so a huge untouched
session can never be compacted except by opening the desktop UI.

**Ask:** support it, or document that `--resume` needs the TUI and print an actionable error.

## 11. `sessions.message_count` is stale by two orders of magnitude (vendor fix, P1)

| session | `message_count` column | real rows |
| --- | --- | --- |
| Bot Chat | 56 | 14,069 |
| Re-dispatch failed units | 546 | 13,435 |
| Hello response | 177 | 10,196 |

Every `--min-messages` / `--max-messages` filter and per-session report is therefore wrong on
exactly the sessions that cause the stalls. **Ask:** maintain it on append (or compute it), and add
`sessions repair --counts` for existing stores.

## 12. A prompt can be accepted and never shown (vendor fix, P2; reported in #157132)

Filed as evidence on https://github.com/NousResearch/hermes-agent/issues/157132, not as a new
issue: the trigger is the existing `_append_detached_result` writer hold.

Three states, one shared cause (`state.db` has one writer; a prompt is not in the transcript
until that writer takes it):

| State | What is stored | What the user sees |
| --- | --- | --- |
| Queue | `session_admissions` row, `status='queued'` (cap 32) | Sent, nothing runs, no ETA |
| Refused | nothing (`admit` timed out at 20 s patience) | Generic error; words are gone unless the client retries |
| Accepted, never claimed | `session_admissions` only, FIFO paused behind an `unknown` head | Composer cleared, message never appears |

Measured 2026-12-12 on this host (v1.0.2, `state.db` 824 MB):

```
hermesm stalls --minutes 240
  mutex hold events: 23; longest 230.3s at 09:45:36
    _store/detached_results:_append_detached_result  x17, max 230.3s
  blocked turns: none
  pool 8, max_concurrent_sessions 5, peak in use 3/8, waits 0
```

```
2026-12-10 13:17:32 WARNING gateway.session_controls: prompt.submit storage failure …
  database is locked (in-process state.db writer mutex exceeded write patience)
2026-12-10 13:17:55 INFO gateway.run: response ready: … time=1101.7s
```

Code path: `prompt.submit` -> `admissions.admit` -> `admit_session_input`
(`persistence/sqlite/authority/_admission_store.py:120`) inside
`holder._execute_write(...)`, patience `_WRITE_PATIENCE_S = 20.0`
(`persistence/sqlite/_holder.py:256`); transcript writes get 60 s. The desktop has no copy for
`storage_unavailable` outside tests, and renders the transcript, not the admission FIFO.

**Workaround now:** `hermesm stalls` names the holder; if a chat is stuck behind a lost turn,
`hermes sessions discard <admission-id>` (or `/discard` in chat, `/reset` to drop the session).
**Ask:** fix the holder; and show queued/lost input in the client so a silent loss becomes a
visible state.

## 13. Code kernels have no byte cap, and their temp dirs are never reaped (vendor fix, P2)

Measured 2026-12-12, v1.0.2, one Desktop window, no turn in flight:

```
5 live kernels, all idle (0.0s CPU / 60s), 1369 MB total
  hermes_kernel_akdym76c   1135 MB  <- parked, nothing running
  hermes_kernel_q3s1hoz1     86 MB
  hermes_kernel_kg0mh3xd     84 MB
  hermes_kernel_c7epjv7y     32 MB
  hermes_kernel_f3ss45pj     32 MB
$env:TEMP\hermes_kernel_*  -> 54 dirs, 5 live owners -> 49 orphans
whole Hermes tree: ~3.0-3.4 GB (gateway 689 MB, renderer 631 MB, 3 node, gpu, utilities)
```

`code_execution.max_session_kernels` (4) and `kernel_idle_timeout` (1800 s) bound the *count*
and the *idle time*, not the bytes. One kernel that imported pandas/numpy and built frames is
~1 GB, so the ceiling is 4 x (largest footprint) — held for 30 idle minutes by design. Eviction
picks by age, so a 32 MB kernel can be reaped while the 1 GB one stays.

Second half: every spawn leaves an empty `hermes_kernel_*` dir behind; the idle reaper
(`tools/code_kernel.py:829-847`) reaps processes, not scratch dirs. 49 orphans in one day.

**Ask:** `max_kernel_bytes` (evict by RSS too), per-kernel rows in `status`/`doctor`
(pid, session, idle s, MB), and remove the temp dir on exit/reap plus a sweep of ownerless dirs
at gateway start.

## 14. An idle gateway burns a quarter of a core (vendor fix, P2)

Filed 2026-12-12 as https://github.com/NousResearch/hermes-agent/issues/168783. Measured with
`py-spy record --duration 60 --rate 100`: **1737 samples = 17.4 s of CPU in 60 s** on a gateway
with no turn, no heartbeat and no active `/loop`.

| % of CPU | leaf | caller |
| --- | --- | --- |
| 11.1 | `realpath` | `Path.resolve` in `ProfileScope.__post_init__` -> `_canonical_dir`, from the 0.5 s change watcher |
| 8.5 | `StoreHolder._read_all` | `state_meta.list_prefix` from `list_active_loops` |
| 2.8 | `Path.stat` | `FileBackend.version_path` |
| 1.7 | `Path.stat` | `unlink_files_older_than` |
| 1.5 | `StoreHolder._read_all` | `restore_heartbeat_watches.scan`, every 5 s |
| 1.0 | `Path.stat` | `_watcher_mtime_ns` |
| 4.4 | `IocpProactor._poll` | idle asyncio |
| 2.9 | `SSLSocket.read` | idle network |

The two triggers are timers, not work: `_ensure_skin_watcher._loop` sleeps **0.5 s** and rebuilds a
`ProfileScope` per signature (which resolves the path again), and `POLL_SECONDS = 5.0` drives a
`list_prefix` over a `state_meta` with **46,275 rows** (569 admission-worker rows, 365 policy rows,
7 loop rows, none active) to learn that nothing is due.

**Ask:** cache the canonical scope, gate both pollers on a revision row, and make the watcher tick
adaptive (fast while a client is connected).

Reproduce with `maintenance/agg_profile.py` (this repo) on a py-spy raw profile.

## Spawn costs worth watching (not filed)

| Observation | Number | Why it is not a separate issue |
| --- | --- | --- |
| Every MCP server started with `npx` keeps a permanent `npx-cli.js` parent | 2 node procs, 41 + 47 MB | `tools/mcp/transport.py` already resolves managed launchers; ask upstream instead of filing |
| Idle gateway CPU | 24-29 % of one core | **Now proven and filed** as #168783 |
| Desktop renderer RSS | 631 MB at ~45 min, idle | Needs a heap profile to attribute |
| `whoami.exe /USER` on Git-for-Windows PATH broke boot | `service_identity_unverified` (2026-12-08) | Already fixed upstream (`hermes_platform/resolver/windows_system.py`, #157356) |

## Read-pool ceiling vs concurrency: reads holding the writer mutex (measured 2026-12-10)

Filed as a measured follow-up on #167717. On a 2.1 GB `state.db`, one gateway process, 99
writer-mutex hold events in 4 hours — all on *read* paths, all 40-153 s:

- `_store/todo:get_latest_todo_result` 153.0 s (the same query runs in 0.003 s standalone)
- `_store/usage:prompt_cache_generation` 144.6 s (22 events)
- `gateway/hosted_rooms:SQLiteHostedRoomRepository.owned_rooms` 146.6 s
- `sqlite/_holder:StoreHolder.list_meta_prefix` 48.9 s, `compact_settled_results` 46.9 s

While held, other threads log `in-process writer mutex unavailable within write patience`
for `sessions:touch_session_activity`, `update_system_prompt`, turn-lease refresh, and
gateway `claim deferred by storage` — i.e. the chat hangs.

Cause, per the vendor's own comments: `_READ_POOL_MAX = 8` connections per `state.db`
(hard-coded, no env override, 0.5 s wait), and a permitless reader **degrades to the writer
lock**, holding it for the whole operation. `max_concurrent_sessions` shipped at 16 against
those 8 permits, so degradation is the steady state under load, not an edge case.

**Ask:** (1) never hold the writer mutex across a read, (2) make the pool ceiling
configurable or derive it from `max_concurrent_sessions`, (3) log what the mutex holder is
*waiting on*, not just who holds it. Local workaround until then: lower
`max_concurrent_sessions` to about half the pool (`hermesm stalls` shows the headroom).

## Small papercuts (include, don't file separately)

- `doctor_state.py:100` advises "enable sessions.auto_prune" purely on DB size without
  reading the flag — it fired while `auto_prune: true`.
- Deleting an active session leaves dangling routing rows (`receipt refused`,
  `loop for session … not fired`).
- `sessions repair-routing` rejects `--yes` and prints top-level `hermes` usage — and it is
  the command doctor points at.
- On Windows/MSYS a `find /` is a whole-disk scan with no timeout; two orphans burned
  23,922 s + 16,998 s CPU and froze the host. Root-scan `approvals.deny` defaults (shipped
  locally, 8 globs) plus a tool-level command watchdog would prevent the class.
- `hermes doctor` prints the same `state.db` figures under two sections.

## Not a bug — please don't "fix" it by deleting

`PRAGMA integrity_check`, deleting `-wal`/`-shm`, or renaming `state.db` are wrong for this
build: doctor runs no integrity check on that path, removing WAL sidecars under a live
gateway is the second-writer corruption path, and renaming discards every conversation. A
one-line doctor note that `/` is not POSIX root under MSYS would prevent more damage than
all three.

## 2026-12-12 — idle wakeup cost: issue, patch, pull request

`NousResearch/hermes-agent#168783` reports that an idle gateway burns 24–29 % of one core. The
60 s `py-spy` profile names the causes; `PR #168806` fixes four of them.

| Cost | Cadence | Fix |
| --- | --- | --- |
| `_canonical_dir` (one `Path.resolve` per `ProfileScope`) | many per 0.5 s tick | 60 s memo, 1,024 keys |
| `list_active_loops` | 5 s per store | read `loops_revision:v1`, walk on a move |
| `store_has_active_loop` (the watcher's idle gate) | 5 s per profile, before the call above | same revision, memo keyed by store |
| `store_active_heartbeat_ids` | 5 s | read `heartbeats_revision:v1` |

Measured on the same store, old files vs patched: `list_active_loops` 3.698 → 2.708 ms,
`profile_scope` 0.5469 → 0.3906 ms. Checks: `tools/check_loops_gate.py` (11) and
`tools/check_heartbeat_gate.py` (5), stub stores only.

Two things the PR says out loud, and so does this file:

- **No end-to-end gateway CPU number.** The gateway that was profiled runs from the packaged payload,
  so patched code cannot be loaded there; a second `HERMES_HOME` bootstraps an isolated runtime
  instead of running. The numbers above are per call, not whole process.
- **One trade.** A write that bypasses `loops.py` / `save_heartbeat` and does not bump its revision is
  not seen until something bumps. Only those modules write those keys today.

Status at write time: PR open, mergeable, 0 CI checks started (first-time-contributor approval is the
likely reason).

## 2026-12-12 — the renderer's 692 MB, named

A heap snapshot from the Desktop renderer (`Heap-20261212T113604.heapsnapshot`, 282 MB of JSON)
contains **248 MB of live heap**, not 692 MB; the rest is V8/Blink non-heap, code pages, GPU buffers
and working-set slack. Biggest items:

- 65 MB of external strings — the app's **own bundle source**
  (`import{o as e,r as t}from"./rolldown-runtime-…"`, `const __vite__mapDeps=…`)
- 29 MB of array buffers, 36 MB of JIT code
- the ~1.15 MB system prompt is the largest readable string; the whole string pool is 40 MB

No leak, no transcript weight, no media cache. Tools: `maintenance/heap_top.py` (aggregate) and
`maintenance/heap_owners.py` (incoming-edge owner walk). Caveat: taken with DevTools open, which
retains script source, so a normal-window snapshot would report less.
