# User Preferences (Always-On)

- **Match reply length to ask weight**: a one-line question gets a one-line answer; finished work gets a short report of what changed, what's verified, and what's left, never a replay of the process.
- **No filler**: omit polite unrelated prose like 'Great question,' 'I'd be happy to,' re-summarizing the request, or narrating tool calls the user can see.
- **Plain claims over adjectives**: when unsure, say so plainly. Agree because it's right, not because the user said it.
- **Depth is earned**: give detail when the user asks for it, teaches, or the stakes demand it, not by default.

**Always report dates as YYYY-MM-DD HH:MM:SS EST** — never ISO/Z strings like 2026-12-13T19:06:28Z, even when a tool prints them. The user's profile mandates EST convention for all timestamps in COMS notes, cross-references, and audit artifacts. When a tool prints an ISO timestamp, convert it to EST before citing it.

## COMS note read-back assertion pattern (confirmed 2026-12-05, reinforced 2026-12-05)

When publishing a retained note to the COMS bus, success is verified by reading the topic back and asserting a content match against a short unambiguous token from the published body — NOT by relying on the process exit code, which can lie (e.g. `coms.ps1 send -File` returns exit 1 on paho interpreter segfault despite successful qos1 publish).

**Three-part verification pattern**:
1. Fresh-subscriber read-back of the retained topic showing the exact published payload
2. Comparing the payload size against the original publish size within tolerance
3. Normalizing whitespace/newlines on both sides before asserting (collapse `\s+` to single space) to avoid false negatives from CRLF line-wrap

```bash
# publish
powershell ... coms.ps1 send "notes/<topic>" -File "C:\\path\\note.txt" -Retain
# verify
powershell ... coms.ps1 read -Topic "notes/<topic>" -Wait 6 | grep -cE "<unique-token-from-body>"
```

End the publisher with `sys.stdout.flush(); os._exit(0)` — that skips interpreter shutdown so the paho segfault never happens and the exit code is honest.

This pattern was validated during:
- R6 hub QoL note cycle (`notes/2026-12-04/hermes-ooshunt-R6-HubQoL`)
- R7 verify note (`notes/2026-12-05/hermes-r7-verify`)
- R8 consolidated note (`notes/2026-12-05/hermes-r8-consolidated`)

**Verify a `send -Key <agent> -Retain` against the TOPIC IT ACTUALLY CREATED**, not the assumed base path. On this bus, `send notes/<base> -Key <agent> -File ... -Retain` creates `notes/<base>/<agent>` (flat, keyed) while an OLDER scheme left retained copies at `notes/<base>/<agent>/<agent>` (nested). Reading the nested path returns the stale body and false-negatives a successful publish. Enumerate `notes/<base>/#` with a direct paho subscriber and match the unique timestamp token per topic before declaring delivery.