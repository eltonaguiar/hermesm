# Pairing a phone to an OpenMausBot home — troubleshooting

## Where the bots actually are
The desktop app is a client; the bots live where the server runs (a Linux box / VPS /
gx10). `~/.openmausbot-server/data/bots.json` on that host lists them. "can't reach
<host>" means the home is unreachable — not a model or permissions problem.

## The app talks to a home ONLY at 127.0.0.1:8799 (its SSH tunnel)
- A home serving on any other port (e.g. `serve --port 8801`) is invisible to the app →
  "can't reach <host>", empty home, no QR.
- Fix by moving the HOME server to 8799:
  ```bash
  U=~/.config/systemd/user/openmausbot-server.service
  cp "$U" "$U.bak.$(date +%s)"
  sed -i 's/"--port" "8801"/"--port" "8799"/' "$U"
  systemctl --user daemon-reload && systemctl --user restart openmausbot-server
  ss -ltnp | grep :8799            # expect 0.0.0.0:8799 when started with --lan
  curl -s http://127.0.0.1:8799/api/health
  ```
- Verify reachability from the CLIENT machine over each path the phone might use:
  `curl http://<lan-ip>:8799/api/health` and `curl http://<tailnet-ip>:8799/api/health`.

## Mint a phone pairing directly on the home host (bypasses the desktop UI)
Run on the HOME box against its running server (standalone `openmausbot serve` has no
in-app approval gate, unlike when the desktop app owns the server):
```bash
cd ~/.openmausbot-server
./node/*/bin/node ./current/node_modules/openmausbot/dist-server/openmausbot.js \
  pair --port 8799 --phone --ttl 24h --public-url "http://<addr>:8799" --label "phone"
```
- `--public-url` sets the host used in the link:
  - same Wi-Fi as the home → the LAN IP, e.g. `http://192.168.2.52:8799`
  - phone on Tailscale (off Wi-Fi) → the tailnet IP, e.g. `http://100.x.y.z:8799`
- It prints `Pairing code XXXX-XXXX-XXXX`, `Link http://<addr>:8799/pair#code=…`, and an
  ASCII QR. Codes are single-use and die at the printed time — mint in the turn you
  hand it over.

## Turn the link into a scannable PNG
The ASCII QR is buried in a log; render a real image for the person:
```python
import segno  # pip install segno (pure-python, tiny)
segno.make("http://<addr>:8799/pair#code=XXXX-XXXX-XXXX", error="m") \
     .save("pair_qr.png", scale=9, border=3)
```
Then deliver the PNG. If the phone opens the page but won't load on an `http://100.x`
Tailscale address, wrap the home in Tailscale HTTPS (`tailscale serve`) and re-mint with
the `https://<host>.ts.net` public URL.

## Notes / pitfalls
- `pair` / `login` from the CLI when the DESKTOP APP owns the server are gated behind an
  in-app "Allow this terminal" prompt shown on `http://127.0.0.1:8799`; if the app blocks
  that page you can never approve — mint on the home host instead.
- `blocked navigation to http://127.0.0.1:8799` in the desktop app's `server.log` is the
  app refusing to load its own pairing/approval webview. Treat it as a RED HERRING for
  "no QR": it only blocks the app's own mint path. First check the real reachability
  causes (port ≠ 8799, localhost binding, localhost advertisement) — the same log also
  carries `own home: <host> ... ERR_CONNECTION_REFUSED`, which is the actual failure. A
  host-side mint (below) is unaffected by the block.
- `ssh tunnel … closed (resolve)` means the app cannot resolve the SSH host alias for its
  tunnel; that is separate from pairing and does not block a LAN/Tailnet pairing.
- A server bound to `127.0.0.1` is reachable "from this machine only"; `pair` then returns
  no external link. Bind `0.0.0.0` (`serve --lan`) first.

## Post-pair jam: "Connecting to your computer…" never completes
The QR page loads (so the port/bind are fine), but after approving the device hangs at
"Connecting to your computer…" forever. Cause: the server ADVERTISED `127.0.0.1` to the
client. `serve --lan` on a host whose private address the server cannot detect still logs
`--lan: this machine has no private network address … reachable from this machine only`
and hands clients a localhost endpoint. Serve must do BOTH — bind LAN and advertise a
reachable origin:
```bash
# in ExecStart (all on one line), or a drop-in with the env var
serve --lan --public-url http://<reachable-ip>:8799 --port 8799 --data-dir ~/.openmausbot-server/data
# drop-in alternative:
#   [Service]
#   Environment="OMB_PUBLIC_URL=http://<reachable-ip>:8799"
```
`--public-url` alone (without `--lan`) switches to proxy mode and binds `127.0.0.1`
only — so keep both flags. After restart the startup log must print
`Reach http://<ip>:8799 ✓ answers as this server`. Crucially, `--public-url` passed to
`pair` only sets the link text; only the SERVE flag/env fixes the endpoints the client
uses after it pairs.

## Single-use code + phone camera (app never pairs)
Scanning the QR with the phone's CAMERA opens the link in the mobile browser, and that
browser session consumes the one-time code. The MausBot APP then finds the code already
used and never pairs (the browser 'works', the app does not). Pair the APP by typing the
code into it (or using the app's own in-app scanner); mint a fresh code per attempt.
