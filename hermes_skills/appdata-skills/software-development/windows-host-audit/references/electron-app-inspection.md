# Electron app bundle inspection (asar, native payloads, live behaviour)

For "is this app secretly mining / trojaned / a memory hog?" when the suspect is
an Electron desktop app. The user's request for a reverse-engineering pass is a
green light to read the bundled code; never execute extracted scripts.

## 1. Map the install

```bash
ls -la "$LOCALAPPDATA/Programs/<app>" "$LOCALAPPDATA/Programs/<app>/resources"
```

Expect: the Electron binary, `resources/app.asar` (UI/main), often a second
huge `server.asar` (web IDE server), `app.asar.unpacked/` (native modules),
`app-update.yml` (update feed), and extra payloads (bundled WSL rootfs, git,
elevation helper). Note every non-JS payload now - they get their own verdict.

## 2. Parse and extract asar without npm

The format is a tiny header plus concatenated files:

```python
import struct, json, os
f = open(asar_path, 'rb')
_, _, _, json_len = struct.unpack('<4I', f.read(16))   # 16-byte header
hdr = json.loads(f.read(json_len).decode('utf-8'))
base = 16 + json_len                                    # file data starts here
# walk hdr['files']: meta with 'files' = directory, 'link' = symlink,
# meta['unpacked'] = NO offset (payload lives in app.asar.unpacked/),
# else data = f.seek(base + meta['offset']); f.read(meta['size'])
```

The `unpacked` entries lacking an `offset` key are the trap: a naive extractor
dies with `KeyError: 'offset'`. Skip them and inspect `app.asar.unpacked/`
separately. Extract both asars into a scratch dir (a 270 MB server bundle is
~27k files, ~40 s - fine).

## 3. Static scan over the extracted trees

Read the main entry from package.json (`main`) first; follow every
`child_process` spawn/exec call and identify what binary it runs and where it
comes from.

Indicator categories to sweep for (ripgrep over `*.js|*.cjs|*.ts`, skip `*.map`):

- **Mining**: mining-pool protocol prefixes, names of well-known miner
  families, index of the major coin algorithms, browser-mining script names.
- **GPU compute**: CUDA/NVML/OpenCL entry-point symbols - a normal Electron
  app has no reason to call them.
- **Obfuscation**: `eval` wrapping a base64 decode of a blob.
- **Exfil endpoints**: tunnelling services, paste sites, file-transfer sites,
  generic webhook receivers - enumerate every hardcoded domain and judge it.
- **Wallet-shaped strings**: bech32 and 0x-hex addresses. Use `rg --pcre2`:
  plain rg rejects look-around with a regex parse error.

Expect false positives in syntax-highlighting assets: monaco language
definition files for Lisp-family languages match coin/mining terms. Check the
file path before believing a hit.

Enumerate outbound domains: `rg -o -h 'https?://[^"'\''\s]+' | sort -u`, then
split expected (vendor, error reporting, auth, package registries, known LLM
APIs) from unexpected.

## 4. Native payloads get their own pass

- `strings` on every small helper `.exe` (elevation helpers are usually benign
  - verify, don't assume).
- Verify archives against their `.sha256` sidecar.
- `tar -tzf` the bundled runtime first; grep extracted scripts for remote
  downloads, miner names, injected SSH keys, and base64-decoded payloads.
- Scan `.node`/`.dll` for the same indicators.

## 5. Live behaviour (observations only, never kill)

```powershell
Get-CimInstance Win32_Process -Filter "Name='<App>.exe'" |
  Select ProcessId, ParentProcessId, CommandLine, WorkingSetSize
Get-NetTCPConnection | Where OwningProcess -in <pids> |
  Select RemoteAddress, RemotePort, State
```

Flag mining-pool port shapes (repeating-digit ports in the 3-7k range, pool
relay ports), raw IPs and non-443 destinations. Check Run keys and scheduled
tasks for persistence, Crashpad reports and logs for the incident window, and a
60 s delta of CPU time + working set to catch hidden compute. Compare file
mtimes under `%APPDATA%/<app>` against the incident window: activity there
proves the app was running at the time, not that it caused anything.

## 6. Fan out with subagents

With the asars extracted, dispatch one subagent per independent angle (app.asar
static, server.asar static, native/unpacked/WSL payloads, live behaviour). Give
each: the extracted absolute paths, the indicator categories above, the
instruction not to execute extracted code, and an evidence requirement (file
path + snippet per claim, verdict per artifact). Self-reports are hypotheses -
the parent re-checks anything decisive.
