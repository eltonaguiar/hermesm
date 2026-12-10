### Session lifecycle: archive is one-way, resume is rejected from the CLI, and the counters lie

Grouped report from one Windows 11 host (`%LOCALAPPDATA%\hermes`, SQLite 3.53.1, `state.db`
2.1 GB / 318 k messages / 5.3 k sessions). Three existing issues already cover the mutex
and compression-trigger problems, so this one only covers what is **not** filed yet — the
lifecycle/UX gaps that made the store unmanageable. Numbers are measured, not estimated.

Related (not duplicated here): #162016 (reads on the writer connection starve leases),
#58745 and #149138 (compression trigger semantics), #156487 (doctor scratch over-reporting
on NTFS junctions).

---

#### 1. `sessions archive` has no undo

`sessions archive --help` offers no `--undo`/`--unarchive`, there is no `unarchive`
subcommand, and `sessions list` has no `--include-archived`:

```
$ hermes sessions archive --help | grep -iE "undo|unarchive|restore"
(no output)
$ hermes sessions --help | grep -i unarchive
(no output)
```

So hiding a session is a **one-way trip from the CLI**. The flag is a plain column
(`sessions.archived`, `auto_archived`), so recovery means `UPDATE sessions SET archived=0`
against a live store — which is exactly what I had to ship locally (`hermesm restore <id>`).

**Ask:** `sessions unarchive <id…>` / `archive --undo`, and `list --include-archived`
(prune already has `--include-archived`, so the query support exists).

#### 2. `archive` looks like a delete and doesn't reclaim anything

Archiving 4,140 sessions changed the store by **1.5 MB** (2,137.3 → 2,135.8 MB); the rows
and their messages remain. That is correct behaviour, but the command's output says only
"N sessions archived", so the obvious reading is "space freed". Users then prune to make the
number move.

**Ask:** print `archived N sessions (hidden, not deleted; database unchanged — run prune to
reclaim)` and/or report the bytes retained.

#### 3. `sessions optimize` cannot get the store, ever

The documented remedy is `gateway stop` → `optimize`. In practice:

```
$ hermes gateway stop
4 live session(s) are running …  hermes gateway stop --yes   # interrupts 4 live session(s)
$ hermes sessions optimize
Store is held by … (recovery guide: …)   exit=1
```

- `gateway stop` refuses without `--yes` whenever a cron/subagent turn is live, and cron
  turns are live almost continuously on a busy host.
- With the `\Hermes_Gateway_Guard` scheduled task enabled, the gateway is respawned within
  seconds and re-claims `state.db`, so even `stop --yes` → `optimize` loses the race. I had
  to disable the guard task, stop, optimize, then re-enable it in a `finally`.

**Ask:** an offline `optimize` that acquires an exclusive lease and fences the guard for the
duration (or a `--take-store` flag that does it), because today the only reliable path is
hand-managed task scheduling.

#### 4. `--resume` plus a one-shot prompt is rejected: `invalid_params`

```
$ hermes --resume local-fc5d81be… -z "reply with exactly: ok"
Error: invalid_params
$ hermes -z "reply with exactly: ok" --resume local-fc5d81be…
Error: invalid_params
```

Reproduced on a **30-message** session, so it is not size/transcript related, and nothing
about it reaches `logs/errors.log` (the message is printed by the CLI only). This removes the
only scriptable way to run one turn in an existing session, which matters because idle
compaction only fires **on a turn** (`idle_compact_after_seconds`, `turn_context_compaction`)
— so a huge, untouched session can never be compacted except by opening the desktop UI.

**Ask:** either support it, or say in `--help` that `--resume` requires the TUI/desktop and
print an actionable error instead of `invalid_params`.

#### 5. `sessions.message_count` is stale by two orders of magnitude

```
SELECT id, message_count, (SELECT count(*) FROM messages m WHERE m.session_id=s.id) real …
local-faf8a9…   col=56     real=14,069
local-38e008…   col=546    real=13,435
local-08be66…   col=177    real=10,196
```

Anything that filters or reports on `message_count` — `archive/prune --min-messages`,
`--max-messages`, doctor's per-session view, `sessions stats` — is therefore wrong on exactly
the sessions that matter. (A related report is #166412 on persisted `model_config` overrides
being ignored; this is the counter, not the config.)

**Ask:** maintain the column on append (or compute it), and add a `sessions repair --counts`
that recomputes it for existing stores.

#### 6. `sessions export` refuses the sessions worth saving

```
Session 'X' has more than 20,000 exportable messages; the JSONL backup is
built in memory and capped per session.
```

The suggested workaround is `sessions.max_export_messages: 0`, i.e. remove the OOM guard.
This blocks "back up before prune" precisely where it matters. **Ask:** stream JSONL to disk.

---

#### Why this cluster matters (what it cost here)

Diagnosing "Hermes is hung" ended in deleting 4 sessions and purging 1,287 more, because
there was no non-destructive, verified path out of a bloated store: archive can't be undone,
optimize can't take the store, and export refuses the largest sessions. I ended up shipping
local wrappers for all three (tiered archive, verified JSONL export with a manifest, and a
flag-flip restore). Each would be unnecessary with the asks above.

Repro artifacts available on request: `hermes doctor` timing breakdown, `errors.log` lines
for the 56.8 s writer-mutex hold, and the export manifest format.
