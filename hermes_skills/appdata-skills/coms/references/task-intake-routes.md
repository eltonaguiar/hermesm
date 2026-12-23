# Inbound task intake — letting a non-Hermes agent file work

Use when a seat on another machine (a Linux framework, a FreeBuff session, anything that can reach this host or the
broker) must hand work to this box's kanban board, or when auditing whether that path still works.

## The contract (all routes accept it)

```json
{
  "title":       "one line, <=120 chars",
  "body":        "what to do, acceptance criteria, file paths, how 'verified' is judged",
  "requester":   "freebuff@linux-01",
  "dedupe_key":  "freebuff-2026-12-08-001",
  "priority":    "high|normal|low"
}
```

- `title` and `body` are required; a request without a body/acceptance criteria becomes an unclosable card — bounce it.
- `requester` is copied into the card body along with the topic it arrived on, so a reviewer can ask a follow-up.
- `dedupe_key` defaults to `topic|title` when omitted. Plain text is accepted: first non-empty line becomes the title.

## Route A — MQTT inbox (works from any box that reaches the broker)

Topic `tasks/inbox/<requester>/<anything>`; retained is fine. Consumer: `kanban_inbox.py` in
`%LOCALAPPDATA%\hermes\scripts\`, registered as a `no_agent` cron (`every 15m`).

Consumer behaviour that matters:

- Reads the broker for a bounded drain window, then processes; a broker outage is a **non-zero-exit warning**, never a
  crash loop.
- Creates the card, records the dedupe key in `state/kanban_inbox_seen.json`, prints `created: Created t_… | <title>`.
- Prints **nothing** when there is nothing new — that is what makes it safe unattended.
- Skips and keeps processing the rest when one message is malformed.

## Route B — ssh straight into the host

```bash
ssh -o BatchMode=yes <user>@<host> 'C:\Users\<u>\AppData\Local\hermes\bin\hermes.exe kanban create --body "why + acceptance" "one-line title"'
```

- Read back the printed `Created t_… (ready, assignee=-)` line; that is the id the requester should quote.
- Non-interactive shells may or may not resolve `hermes` — verify per host rather than assuming, and always give the
  full path in the docs because it works either way.
- Needs a key authorised for that Windows account; a stranger without one cannot use this route.

## Route C — file drop over scp/sftp

```bash
scp task.json <user>@<host>:hermes-inbox/
```

The same consumer scans that inbox, creates the card, and moves the file to `hermes-inbox/processed/` on success
(so nothing is retried); a duplicate key also moves it to `processed/` rather than filing twice.

## The probe (prove the routes rather than documenting them)

`intake_route_probe.py`, `no_agent` cron (`every 30m`):

1. ssh: run the `kanban list` command twice — full path and bare name — and record both exit codes.
2. scp: write a probe JSON, copy it in, assert the file exists, then delete it (never leave a probe task for the consumer).
3. mqtt: TCP connect then publish to `tasks/health/probe` **only**.

It writes `state/intake_route_status.json` (`healthy`, per-route `ok`, the verified port/user/key/binary) and republishes
the verdict on a retained note. Quiet stdout when all three pass, one line per failing route and exit 1 otherwise.
Prove the failure path once by pointing it at an unreachable broker — a probe that has never been seen to fail is a
log line, not a check.

## Pitfalls

- **Bare `ssh`/`scp` can resolve to a packaged (MSIX) git payload on Windows, and `CreateProcess` on that path is
  denied from a cleaned environment** (`PermissionError: [WinError 5] Access is denied`) while the same command works in
  an interactive shell. A probe that trusts PATH therefore reports the route broken. Pin the system client
  (`C:\Windows\System32\OpenSSH\ssh.exe`, same for `scp`) with a PATH fallback, and say which binary was used.
- **A probe that publishes into the real inbox files a card every cycle.** Health traffic goes to `tasks/health/…`.
- **Test dedupe by running the consumer twice.** Once proves creation; twice proves it is safe to run on a timer.
- **Do not promise to cancel another seat's queued chat messages.** Those live in the desktop process, not `state.db`;
  convert work into cards and say what you converted.
