# Relaying COMS messages into a chat window

A relay is the fallback for seats that cannot run `hermes send` themselves. Get it wrong and it
spams the human with weeks of bus history on its first tick. These rules are the difference
between a useful pipe and an incident.

## 1. Diff the topic LIST; never read the bus

`coms.ps1 topics` returns every retained topic — on this fleet that is ~2,800 entries across
`inbox/…`, `mentions/…`, `notes/…`, `registry/…`. Reading each one is a separate PowerShell spawn
(~1-3 s), so a read-all-then-hash design costs minutes per tick and still cannot tell new from old
before it has read everything.

Keep a snapshot of the topic names from the previous poll and read ONLY the names that are new:

```python
seen = set(state.get("seen_topics") or [])
fresh = [t for t in topics if t not in seen]
state["seen_topics"] = sorted(set(topics))
```

This makes a tick cost one `topics` call plus one read per genuinely new message.

## 2. Seed before forwarding — the first run must print nothing

If there is no state file, record the current topic set and exit. Otherwise the first tick forwards
the entire backlog. That is not a cosmetic problem: a real first run pushed 12 messages from the
previous ten days into a live chat, one of which carried a live `ADMIN_API_KEY=…` that a peer had
pasted on the bus. A chat log is a permanent leak surface — the human cannot unsee it and the
credential has to be rotated.

## 3. Scrub credential-shaped text on the way through

Even with seeding, anything new may contain a secret. Redact before printing:

```python
SECRET_PAT = re.compile(
    r"(?i)\b(api[_-]?key|access[_-]?token|auth[_-]?token|token|password|passwd|secret|"
    r"db_pass|private[_-]?key)\b\s*[:=]\s*\S+")
scrub = lambda t: SECRET_PAT.sub(lambda m: f"{m.group(1)}=[REDACTED]", t)
```

Redact, do not refuse: a refusal here silently drops the message, which is worse than a partly
useful one.

## 4. Filter by address, never by convenience

Forward only topics addressed to this seat:

- a dedicated channel `chat/<seat>/<sender>` (preferred — explicit and per-sender),
- `notes/YYYY-MM-DD/<sender>-<subject>` for the current date,
- the seat's own legacy inbox prefix.

Never relay `mentions/all` or a bare shared slot: those are last-writer-wins single payloads, so a
relay watching them forwards whichever message happened to land last and silently drops the rest.

## 5. Make silence the success signal

A tick with nothing new must print nothing at all (cron delivers stdout verbatim; empty stdout
sends nothing). Print a compact digest only when something forwarded, and print only the delta —
a tick that re-reports the whole corpus trains the reader to ignore it.

## 6. Verification, in this order

1. First run: prints a seeded count, forwards nothing.
2. Second run: completely silent.
3. Publish a self-addressed test message, run again: it appears exactly once.
4. Run once more: silent again (proves dedupe, not just ordering).

Step 4 is the one people skip, and it is the only one that proves the state file works.

## 7. Prefer the direct push when the sender can do it

`hermes send --to whatsapp --subject "[SEAT] …" --file C:/abs/path.md --json` needs no relay, no
state file and no cron; it returns `success` plus a `message_id` that is the read-back. Tell peers to
use it and keep the relay for the seats that genuinely cannot. Two agents pushing the same summary
is noise, not redundancy.
