# Browser-troubleshooting for the agent Chrome profile (CDP 9240)

Use when the agent profile stops loading pages while the user's other browser works fine. Work the layers in order — each has a distinct fix.

## Layer 1 — is the CDP endpoint alive?
```bash
curl -s http://127.0.0.1:9240/json/version   # 200 browser/158 -> endpoint alive
curl -s http://127.0.0.1:9240/json/list        # targets; expect >=1 page target + LastPass service_worker
```
Empty `page` targets (about:blank / new-tab-page) plus a working endpoint usually means the renderer/network service is wedged, not the port.

## Layer 2 — navigation test (playwright, authenticated context)
```python
from playwright.sync_api import sync_playwright
import time
with sync_playwright() as p:
    b = p.chromium.connect_over_cdp('http://127.0.0.1:9240')
    pg = b.contexts[0].new_page()
    try:
        pg.goto("https://example.com", wait_until='domcontentloaded', timeout=20000)
        time.sleep(1); print("OK", pg.title())
    finally:
        pg.close(); b.close()
```
- "Target page, context or browser has been closed" on BOTH existing and new pages -> the agent-profile browser is wedged (stale network/renderer service). Restart it (below).
- `net::ERR_NAME_NOT_RESOLVED` -> host/DNS problem, not the browser. Go to Layer 3.

## Layer 3 — host DNS diagnosis
```bash
nslookup example.com            # system resolver (router, e.g. 192.168.2.1)
nslookup example.com 8.8.8.8   # public resolver
```
If the system resolver returns NXDOMAIN / "Non-existent domain" for names the public resolver resolves, the router DNS is broken or selective. A working "other Chrome" does not disprove this — Chrome's Secure DNS (DoH) bypasses the system resolver, so it can resolve what the host cannot. The agent profile has no DoH/proxy configured (Preferences: proxy={}, net={}), so it inherits the broken resolver.

Fix (reversible): pin the active adapter to public resolvers and flush.
```bash
netsh interface ipv4 set dnsservers name="Ethernet 3" source=static address=8.8.8.8 register=primary validate=no
netsh interface ipv4 add dnsservers name="Ethernet 3" address=1.1.1.1 index=2 validate=no
ipconfig /flushdns
```
Verify in order: `nslookup example.com` resolves, then the Layer-2 playwright test returns OK. Use the ACTIVE adapter name from `netsh interface show interface` (Connected state).

## Restarting a wedged agent profile (only when Layer 2 shows closed-target errors)
1. Identify the profile's process tree by command line — never by guessing PIDs, never touching the user's Default browser:
```powershell
Get-CimInstance Win32_Process -Filter "name='chrome.exe'" | Where-Object { $_.CommandLine -match 'chrome-agent-profile' } | Select ProcessId,ParentProcessId,CommandLine
```
2. From the bash terminal: `taskkill /F /T /PID <root-pid>` (root = the --remote-debugging-port=9240 process; /T kills its children, all of which carry the same --user-data-dir).
3. Relaunch: `python C:/Users/zerou/AppData/Local/hermes/scripts/worthlesspieceofshitbrowser.py`. Verify output has a real page target and `LASTPASS_SERVICE_WORKER: True`.
4. Re-run the Layer-2 navigation test.

## Pitfalls
- `ipconfig /flushdns` alone does NOT fix a router that answers NXDOMAIN — the bad answers come from upstream, not the local cache. Only changing the resolver (or the router) helps.
- A freshly relaunched profile may still show ERR_NAME_NOT_RESOLVED if the DNS issue is unresolved — the restart fixes the wedged browser, not the broken resolver; diagnose both.
- To find the active adapter: `netsh interface show interface` (State=Connected); the DHCP-supplied DNS line shows the router, a Statically Configured line may already exist on another adapter.
