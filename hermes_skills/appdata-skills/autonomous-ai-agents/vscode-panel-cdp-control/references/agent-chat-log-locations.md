# Where the three VS Code agents store their conversation history

Needed when the user asks to find, read, export, diff or share agent chat logs — not when driving the
panels (for that see the parent skill). The map below was verified by walking the filesystems.

## The split nobody expects: local UI, remote extension host

With Remote-SSH, **VS Code's UI runs on the local machine while the extension host runs on the remote
host**, and different agents migrated at different times. So the stores are split across two machines and
looking on only one reads as "the logs do not exist".

| Agent | Store | Host | Size / count |
|---|---|---|---|
| **Zoo Code** | `~/.vscode-server/data/User/globalStorage/zoocodeorganization.zoo-code/tasks/` | **remote** | 406 tasks, 402 MB |
| **Kilo Code** | `C:/Users/<you>/AppData/Roaming/Code/User/globalStorage/kilocode.kilo-code/tasks/` | **local** | 204 tasks, 6.4 GB |
| **Copilot Chat** | `.../Code/User/workspaceStorage/<hash>/chatSessions/*.jsonl` | **local** | 41 sessions (newest alone 62 MB) |
| Cline (if present) | `.../globalStorage/saoudrizwan.claude-dev/tasks/` | local | 43 tasks, 3.3 GB |
| **Hermes (this agent)** | `%LOCALAPPDATA%/hermes/state.db` — SQLite, tables `sessions` + `messages` | local | 996 sessions, 78k messages |

Discover the stores rather than trusting this table — extensions get renamed and re-scoped:

```bash
# remote
ls -d ~/.vscode-server/data/User/globalStorage/*/ | sed 's|.*globalStorage/||'
# local (Windows)
ls -d /c/Users/<you>/AppData/Roaming/Code/User/globalStorage/*/ | sed 's|.*globalStorage/||'
```

A `tasks/` directory with **zero** entries is a strong signal the agent stores history elsewhere —
Kilo's remote globalStorage held 580 KB and no tasks at all while its real 204-task store sat on the
local disk. Check both hosts before concluding the history does not exist.

## Which workspace hash is the live one

Copilot keys sessions by workspace. Match the hash to the folder before reading anything:

```bash
for d in /c/Users/<you>/AppData/Roaming/Code/User/workspaceStorage/*/; do
  grep -qi '<project-name>' "$d/workspace.json" && echo "$d: $(cat $d/workspace.json)"
done
```

`workspace.json` holds `{"folder": "vscode-remote://ssh-remote%2B<host>/<path>"}`. The `%2B` is an encoded
`+`; do not search for the literal string `+`.

## Formats

**Cline-family (Kilo, Zoo, Cline)** — one directory per task containing:

- `api_conversation_history.json` — `[{role, content}, ...]`, the LLM-side transcript (up to ~450 KB/task)
- `ui_messages.json` — the rendered UI event stream
- `task_metadata.json`, `history_item.json` — labels, timestamps, token counts

**Copilot Chat** — append-only JSONL, not JSON. The first record is `{"kind": 0, "v": {...}}` holding a
full snapshot with `v.requests[]`; later records are `kind: 2` key/value patches against it. Read the
last `kind 0` and ignore the patches.

Inside each request, read **`message.text`** for the prompt (a `parts[]` array sits beside it and may hold
the same text in fragments) and treat **`response` as polymorphic — it is a list of `{value}` objects in
some requests and a plain dict in others**, so handle both or you silently drop half the turns and the
session parses as empty.

`state.vscdb` in `globalStorage/github.copilot-chat/` is **0 bytes** on this install and is not the
history — a zero-length file there is not evidence the history is missing.

## Why you cannot just hand one agent another's folder

Three reasons, all measured, and they shape the design:

1. **Volume.** 6.4 GB + 402 MB + 62 MB in a single session file. Any agent fed that wholesale exhausts its
   context before reaching one useful line.
2. **Secrets.** These transcripts contain API keys, tokens and database credentials pasted in by hand or
   echoed by tools. Sharing them raw moves live credentials onto a bus and into git permanently.
3. **Noise.** Most turns are tool chatter and re-reads; the decision that matters is one line in fifty.

**Share digests, not transcripts.** For each agent write one markdown file — newest N conversations, last
few turns each, every message clipped, credentials regex-scrubbed (`sk-`, `ghp_`, `github_pat_`,
`AKIA`, `gsk_`, `xai-`, `Bearer <token>`, `password=`) — plus an index naming who wrote what and how
fresh it is. Keep them under a few hundred KB total so an agent can actually read all three.

**Verify before declaring it shared, in this order.** (1) The collector's own count must be non-zero per
agent — a `0 conversations` line means the parser or the enumeration is wrong, not that the agent has no
history. (2) Re-scan the *output* for the secret patterns and require **zero** hits; the scrubber silently
missing a new key shape is the failure that matters. (3) After copying to the shared location, re-list it
**on the host the agents actually read** and open one line — a local `ls` proves nothing about a remote
path, and a digest nobody can open is not shared. (4) State the generation timestamp inside each file so a
stale digest is recognisable as stale instead of being trusted as current.

**Write the bridge where the agents can read it.** The panels operate on the REMOTE workspace, so a
shared folder must live under the remote project path (e.g. `<remote-project>/.agent-bridge/`), not on
the local disk — and because Kilo and Copilot live locally while Zoo lives remotely, one collector has to
run on each host and the outputs be copied together.

## The fourth seat has no log folder at all

Hermes keeps its transcript in SQLite, not a task directory. A collector that only knows the
Cline/Copilot shapes reports `0 conversations` for it, and the user is then told their own agent has no
log — which is the one seat whose history they most want included.

```python
import sqlite3
con = sqlite3.connect(f"file:{db}?mode=ro", uri=True, timeout=15)   # READ-ONLY: Hermes is writing to it
cur.execute("SELECT id, title, last_activity_at FROM sessions ORDER BY last_activity_at DESC LIMIT ?", (12,))
cur.execute("SELECT role, content FROM messages WHERE session_id=? AND role IN ('user','assistant') "
            "AND COALESCE(content,'')<>'' ORDER BY id DESC LIMIT ?", (sid, 6))
```

- **Open it `mode=ro`.** Hermes holds the database in WAL; a second writer connection from another process
  can block or be blocked, and the read would then fail in a way that looks like a missing table.
- **`last_activity_at` is a float epoch, not a string.** `when[:19]` raises `TypeError: 'float' object is
  not subscriptable` — use `datetime.fromtimestamp(float(when))`.
- **Filter to `role IN ('user','assistant')`.** `tool` rows dominate (78k messages across 996 sessions)
  and carry the credentials; including them makes the digest mostly tool echo and defeats the scrubber.
- The row count is the sanity check that the parser ran: a real store yields hundreds of sessions, so a
  digest of `0` means the schema assumption was wrong, not that the agent was idle.

## Parsing pitfalls

- A `kind 0` snapshot can be followed by dozens of `kind 2` patches; parsing only the first line of the
  file loses most of a long session, and parsing only patches loses the base.
- **The two families enumerate DIFFERENTLY, and getting it backwards yields zero conversations rather
  than an error.** Cline-family (Kilo/Zoo/Cline) is one *directory* per task; Copilot is one *file*
  (`.jsonl`) per session with no subdirectories at all. A collector that walks subdirectories and returns
  `[]` for Copilot looks exactly like "Copilot has no history". Enumerate by kind: dirs for Cline-family,
  `glob('*.jsonl')` for Copilot.
- Task directories are keyed by UUID, not date — sort by `mtime` of the directory, not by name.
- `api_conversation_history.json` mixes `role: system|tool|user|assistant`; filtering only for
  `assistant` drops the instructions that explain what the agent was asked to do.
- Paths handed to a **native** Python/`scp` binary must be `C:/...` form; an MSYS `/c/Users/...` path fails
  with `No such file or directory` even though bash resolves it fine.
- Feed the remote collector the same script by `scp`, then run it by name — a nested heredoc containing
  quoted f-strings dies with `SyntaxError: unexpected character after line continuation character`.
