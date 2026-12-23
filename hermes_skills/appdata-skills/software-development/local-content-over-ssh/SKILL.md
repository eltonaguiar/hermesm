---
name: local-content-over-ssh
description: Expose local files or notes as a read-only SSH service.
version: 1.0.0
author: Hermes Agent
license: MIT
platforms: [windows, macos, linux]
metadata:
  hermes:
    tags: [ssh, paramiko, services, browse, windows, automation]
    category: software-development
    related_skills: [hermes-agent, windows-host-audit]
---

# Local content over SSH

## When to Use

Any request shaped like "publish X so I can browse it over SSH", "give me a path I can paste from Windows or
Linux and read <docs/skills/logs>", or maintenance of an existing read-only SSH browser (add a collection,
change the port, rotate the secret, restart after reboot). Use it instead of handing over a file path that only
works on the machine that produced it.

Expose a directory tree (a skill library, a log archive, a docs folder) so any Windows or Linux client
browses it with the stock `ssh` client and nothing to install on the client side.

Target shape: `ssh -p <port> <user>@<host>` opens a menu, `ssh -p <port> <user>@<host> /<item>` prints one
item, `ssh ... search <word>` greps the corpus. Read-only; never a shell.

## Procedure

1. **Check what is already listening before writing a server.** A host often runs a real sshd on 22
   (`sc query sshd` on Windows). A second, self-contained server on its own port is cheaper and safer than
   editing `sshd_config` (which needs admin and would affect every existing session).
2. **Pick the transport.** `paramiko` gives you auth, channels and exec/shell requests in ~250 lines and needs
   no admin; install it with the interpreter's own package manager, user scope (`python -m pip install paramiko`).
3. **Keep identity next to the code, never in the repo:** a host key generated once at startup, plus the
   operator's chosen secret stored outside version control, plus an optional public-key allowlist if you want
   key-based login. Client-side paste-ability matters more than elegance: hand the user both the command line
   and the secret, and say where the allowlist lives.
4. **Index by the item's own declared name, not by its directory.** Directory names drift from the name
   inside the file (`autonomous-ai-agents/parallelize/` holds a skill named `parallel-dispatch`). Index the
   declared name as the primary key and keep dirname + relative path as aliases so both spellings resolve.
5. **Resolve a request in this order:** exact key -> declared name -> alias -> unique substring -> "no match".
   Never fuzzy-match on the first hit; that silently serves the wrong document.
6. **Support two request shapes on one code path:** an exec request (`ssh host /item`) returns text and exits;
   a shell request starts a REPL loop. Both need the same renderer.
7. **Verify with the real client, not only your library.** Loopback plus the LAN IP, key AND secret auth, and a
   one-shot `list`/`/item`/`search`/`files` for each. `ssh -vv` when it hangs tells you which stage died.
8. **Make it survive a reboot and a crash:** a per-user scheduled task at logon (Windows `schtasks /SC ONLOGON`)
   or a systemd user unit, plus a `start.cmd`/`start.sh` that clears `PYTHONPATH`/`PYTHONHOME` before launching.
9. **Open the firewall port explicitly** (`netsh advfirewall firewall add rule ... localport=<port>`) and say
   plainly that the service is LAN-scoped unless the user asks for a tunnel.

## Pitfalls that cost real time

- **Do not set `SO_REUSEADDR` on Windows.** It lets a second process bind the same port silently, and requests
  then land on whichever listener won the race — you debug new code while stale code answers. Use
  `SO_EXCLUSIVEADDRUSE` (when available) so a duplicate bind fails loudly; check `netstat -ano | grep <port>`
  for more than one listener before believing a fix landed.
- **An exec request arrives AFTER the channel opens.** `transport.accept()` returns as soon as the session
  channel opens, before `exec`/`pty-req` are delivered, so reading the command immediately yields `None` and
  you fall into the interactive path — the client sits waiting for output and looks hung. Clear an event in the
  handler and wait on it (~10 s) before deciding "exec vs shell".
- **Use one handler instance per connection.** A single shared `ServerInterface` carries `self.command` across
  clients: two simultaneous sessions execute each other's command.
- **`Channel` has `get_pty()` but no `get_terminal_size()`.** Capture width/height in
  `check_channel_pty_request(channel, term, width, height, pixelwidth, pixelheight, modes)` and default to
  ~110x40 when there is no pty. Calling a method that does not exist throws inside the channel thread and
  closes the channel — which the client reports as an instant disconnect with no message.
- **Never page/key-wait inside an exec response.** A pager that calls `msvcrt.getwch()`/`input()` never returns
  when no tty is attached, so the remote `ssh host list` hangs forever. Emit the full text for exec; keep
  interaction only in the shell path that actually has a pty.
- **Log exceptions instead of swallowing them.** A bare `except: chan.close()` turns every bug into
  "auth works, then nothing" — print the traceback server-side, it is the only diagnostic you get.
- **Convert newlines explicitly.** Client and server disagree on `\n` vs `\r\n`; normalise the payload before
  `sendall` or output arrives with doubled carriage returns.

## Verifying a publish path over the same transport

When the service also carries content you publish elsewhere, verify the BYTES, not the CLI's rendering: a
Windows subscriber that prints a payload through text mode doubles every CRLF, so a correct 100 KB document
hashes differently from the file on disk. Subscribe/fetch in binary and compare `sha256` of the raw payload
before telling anyone a publish succeeded.
