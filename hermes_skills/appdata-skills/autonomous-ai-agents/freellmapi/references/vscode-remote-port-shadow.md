# Windows-local service shadowed by VS Code Remote-SSH port forwarding

Symptom: a Windows-local app (e.g. FreeLLMAPI) whose UI loads `http://127.0.0.1:<PORT>/` shows a blank black
window / `ERR_EMPTY_RESPONSE`, and `curl 127.0.0.1:<PORT>` hangs (HTTP 000), while the LAN bind
`http://<lan-ip>:<PORT>` returns 200. The app log shows
`electron: Failed to load URL: http://127.0.0.1:<PORT>/ ... ERR_EMPTY_RESPONSE`.

Mechanism: VS Code Remote-SSH forwards a REMOTE listener (or a persisted tunnel entry) onto the Windows loopback
port, so the specific `127.0.0.1:<PORT>` socket is owned by `Code.exe` (a `node.mojom.NodeService` utility) and
connections to localhost hit VS Code instead of the app's `0.0.0.0` bind. It re-binds in seconds, so killing the
forwarder process is not durable.

## Diagnose (all read-only)

1. Who owns the loopback port (a `Code` owner next to the app on `0.0.0.0` = VS Code forward shadow):

   ```powershell
   Get-NetTCPConnection -LocalPort <PORT> -State Listen | ForEach-Object {
     $p = Get-Process -Id $_.OwningProcess -ErrorAction SilentlyContinue
     "{0} {1} pid {2}" -f $_.LocalAddress, $p.ProcessName, $_.OwningProcess
   }
   ```

2. The persisted replay list VS Code restores on reconnect (why it keeps coming back):

   ```python
   import sqlite3, os, json
   p = os.path.expandvars(r"$APPDATA/Code/User/globalStorage/state.vscdb")
   c = sqlite3.connect(f"file:{p}?mode=ro", uri=True)
   for k, v in c.execute("select key,value from ItemTable where key like 'remote.tunnels.toRestore%'"):
       try:
           for e in json.loads(v):
               print(k[:40], e.get('remotePort'), '->', e.get('localPort'), e.get('source', {}).get('description'))
       except Exception:
           pass
   ```

   A `remote:<PORT> -> local:<PORT>` entry WILL shadow the app; a `remote:<PORT> -> local:<other>` entry will not
   (it occupies `<other>` instead).

3. Remote respawn source: on the SSH host, `ss -ltnp | grep <PORT>` may show an `ssh -f -N -L ...` tunnel, and
   `crontab -l | grep <PORT>` often reveals a keep-alive that recreates it every few minutes.

## Fix

- Stop the specific forward: VS Code **Ports** panel → right-click the row → **Stop Forwarding Port** (or the
  inline ⊗). A relabel / `onAutoForward: ignore` alone does NOT stop an already-active forward.
- Settings (apply on next window reload): `remote.autoForwardPorts: false` and
  `remote.portsAttributes: {"<PORT>": {"onAutoForward": "ignore"}}`.
- Remove the remote-side tunnel AND its crontab keep-alive (back up the crontab first), or VS Code keeps
  re-forwarding the port the tunnel exposes.
- Restart the app so its window reloads the UI.
- Verify: only the app listens (on `0.0.0.0:<PORT>`); `curl 127.0.0.1:<PORT>` = 200 and `GET /` returns the HTML.

## Do not

- Do not bump the app's server port to dodge the shadow — the SPA hard-codes its API base at
  `http://127.0.0.1:<configured-port>`, so the new port serves the HTML but the UI stays blank.
- Do not repeatedly kill the `Code.exe` forwarder — it re-binds within seconds; fix the persisted forward / tunnel.
- Do not trigger a full VS Code window reload just to apply a setting when the user has live terminals; prefer the
  targeted Ports "Stop Forwarding" action and coordinate any reload.

## Cross-host access after disabling forwards

Loopback shortcuts die with the forward; use LAN IPs and verify each. Linux-local consumers keep using the host's own
`127.0.0.1:<port>`; only Windows-side consumers of the old forwarded ports are affected.
