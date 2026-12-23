# Vendor and third-party process forensics

For "what is this process, is it safe, what is it sending".

## Order of work

1. Identify: `Get-CimInstance Win32_Process` → `ExecutablePath`, `CommandLine`,
   `ParentProcessId`, session, owner.
2. Provenance: `Get-AuthenticodeSignature` (Status + `SignerCertificate.Subject`)
   and `Get-FileHash -Algorithm SHA256`.
3. Version resource: `FileVersion`, `CompanyName`, `ProductName`,
   `FileDescription`. These identify the product even when the filename does not.
   A literal `TODO: <Company name>` field is sloppy vendor packaging, not a
   missing signature — check the signature before drawing a conclusion.
4. Network: `Get-NetTCPConnection` / `Get-NetUDPEndpoint` filtered by PID, then
   `Resolve-DnsName -Type PTR` on each distinct remote IP.
5. What starts it: service row, scheduled task, Run key, or parent process.
6. Only then judge.

## MSIX / Store apps report NotSigned

The signature lives on the package, not the PE file. Loose binaries under
`C:\Program Files\WindowsApps\...` will show `NotSigned`. Resolve instead:

```powershell
Get-AppxPackage | Where-Object { $_.PackageFullName -like '*<name>*' } |
  Select-Object Name, PackageFullName, SignatureKind, Publisher, Status
```

`SignatureKind: Store` plus `Status: Ok` is the real verdict. Treating MSIX
`NotSigned` as a finding generates a stream of false positives (Hermes Agent,
Paint, Xbox, Armoury Crate).

## VirusTotal by hash, not upload

Hash first (`Get-FileHash -Algorithm SHA256`), then look the hash up. Vendor
binaries are almost always already known, so an upload is unnecessary and slower.

- The VT web app is an SPA; `document.body.innerText` comes back empty. Read the
  verdict from `cdp('Accessibility.getFullAXTree')` and regex the node names for
  `\d+\s*/\s*\d+`.
- **Single-engine hits are noise.** A 1/70 result on a vendor-signed binary,
  where the engine differs between files (one low-prevalence engine per file), is
  heuristic noise. Three different engines each flagging one different file is
  the signature of noise, not of a family of trojans.
- A 0/N result plus a valid vendor signature plus a Program Files / TrustedInstaller
  path is as clean as this method gets.

## Enumerating endpoints without a packet capture

Read the binaries and regex for URLs — it is fast, needs no elevation, and shows
what the app *can* contact:

```python
import re, collections
pat = re.compile(rb'https?://[A-Za-z0-9\.\-_/:%\?=&~]{4,120}')
hosts = collections.Counter()
for m in pat.findall(open(path,'rb').read()):
    h = re.sub(r'^https?://','', m.decode('ascii','ignore')).split('/')[0].split(':')[0].lower()
    if '.' in h: hosts[h] += 1
```

Filter out certificate plumbing (`crl.`, `ocsp.`, `crt.`, `sectigo`, `digicert`)
before reading the list — those dominate the raw counts and mean nothing.

Interpretation notes:
- `assets.*` / `marketplace.*` / `*.cloudfunctions.net` on the vendor's own domain
  = vendor CDN and backend.
- `crashpad_handler.exe` with product `Sentry Native SDK` = crash reporting is
  being sent. Worth one line to the user as a privacy note, not a finding.
- Certificate-revocation URLs only, in a service binary, with no other hosts,
  means that binary does no application networking.

## Loopback vs LAN listeners

Classify every listener before reporting exposure:

| Binding | Meaning |
|---|---|
| `127.0.0.1:port` | local IPC/UI only — not reachable from the network |
| `<LAN-ip>:port` | reachable from the LAN — report it |
| `0.0.0.0:port` | every interface — report it, and check whether auth is enforced |

A monitoring/security tool that itself opens LAN ports is worth calling out: the
network dashboard may be *increasing* the surface it is meant to show. Check its
settings file for a discovery flag before assuming the ports are passive.

## Respawn test (do this before claiming a saving)

```powershell
$p = Get-Process <name> -ErrorAction SilentlyContinue
"before: $($p.Count) procs, $([math]::Round(($p|Measure-Object WorkingSet64 -Sum).Sum/1MB,1)) MB"
$p | Stop-Process -Force
Start-Sleep -Seconds 20
$a = Get-Process <name> -ErrorAction SilentlyContinue
"after: $($a.Count) procs, $([math]::Round(($a|Measure-Object WorkingSet64 -Sum).Sum/1MB,1)) MB"
```

If it returns, find the parent service and say so. Do not report the task
schedule as the cause when a service is doing the respawning.

## Attributing memory to autostart

Group by process *family* (all instances summed) before ranking — browsers and
WebView2 apps are 20+ processes and dominate a raw per-process list misleadingly.
Separate "what is running" from "what autostarts it": a service can be 45 MB and
load-bearing while a UI renderer tree is 500 MB and cosmetic.

Also state total RAM and free RAM. On a 64 GB machine with 43 GB free, nothing is
under memory pressure and "hog" means "wasteful autostart", not "causing a
problem" — saying which one you mean keeps the recommendation honest.
