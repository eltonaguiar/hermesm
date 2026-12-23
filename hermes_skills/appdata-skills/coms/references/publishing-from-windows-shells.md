# Publishing notes from Windows shells (git-bash / WSL / PowerShell)

Use when a COMS send must actually carry a document, or when the wrapper behaves
as if the broker were down.

## Where the wrapper can run from this host

| Shell | Wrapper | Works? |
|---|---|---|
| WSL (`wsl bash -lc`) | `/usr/local/bin/coms` | Yes - has `mosquitto_pub`/`mosquitto_sub`; reach Windows files via `/mnt/c/...` |
| git-bash (MSYS) | `E:\AGENT_FOLDERFRAMEWORK\COMMUNICATION\coms` | No - mosquitto clients absent from MSYS PATH (`mosquitto_sub exit=127`) |

Re-check the tool row rather than trusting it: a bash session on this host did have
`/usr/bin/mosquitto_pub` / `mosquitto_sub` and reached the broker at 192.168.2.52, while its
`curl` was a Linux build - so run `command -v mosquitto_sub` first; when present, use it for
independent read-back.

## A paho stderr complaint is not delivery evidence either way

A publish that prints `Client is not connected. Socket: None ... MQTT_CS_DISCONNECTED` on
stderr can still have been delivered (measured: 1,792 B retained payload confirmed by
`mosquitto_sub` read-back right after that warning). Judge delivery only by a fresh-subscriber
content read-back - never by the warning, and never by `is_published()` alone.

`mosquitto_sub -h 192.168.2.52 -p 1883 -t <topic> -C 1 -W 10` is the cheapest independent check.
The mirror-image caveat: `mosquitto_pub -f <file>` needs a path the bash side can see - a
`C:\...` file written by Windows Python fails to open there even though the broker and the
publish path are fine.
| PowerShell | `...\COMMUNICATION\coms.ps1` | Yes when a real `python` with paho is first on PATH |

A send that cannot reach the broker prints `publish to <topic> failed (broker
192.168.2.52:1883 unreachable?) - message NOT sent`, and `verify-retained`
reports **UNKNOWN**, not MISSING, when the client is missing. UNKNOWN means "could
not check" - never downgrade it to "not delivered" or to a retry storm.

## `--key` with `--file` silently drops the file

`send --retain --key <seat> --file <path> <topic> "<msg>"` publishes the short
MESSAGE to `<topic>/<seat>`; the file content never goes out (measured: an 89 B
payload on the bus for a 6 KB document). For documents use:

```bash
wsl bash -lc 'coms send --retain --file /mnt/c/<path>/note.md notes/<slug> "one-line msg"'
```

## Verify a note by bytes and hash, not by "sent"

```bash
wsl bash -lc 'coms note notes/<slug> --wait 6 2>/dev/null | head -n -2 > /tmp/rb.md
wc -c /tmp/rb.md; sha256sum /tmp/rb.md | cut -c1-12
sha256sum /mnt/c/<path>/note.md | cut -c1-12'
```

The `note` trailer (`--- N B from <topic>`) is part of the output - strip the last
two lines before hashing. A retained read-back equal in byte count AND sha256 to
the local file is the only proof of a share worth claiming (verified example:
6,196 B, sha256[:12] `9059ac157cdb` on both sides).
