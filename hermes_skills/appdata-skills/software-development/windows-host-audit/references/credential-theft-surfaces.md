# Credential theft and keylogging surfaces

Answering "is anything keylogging or stealing tokens".

The core discipline: **capability is not evidence.** Every app that draws UI
links `user32`; every remote-control tool has legitimate input APIs. Report
"capability present, expected for this product" separately from "evidence of use".

## A. Check the mechanisms, not the process list

An attacker needs one of a small number of interception points. Verify each:

| Mechanism | Where | Clean means |
|---|---|---|
| Keyboard/mouse filter driver | `HKLM\SYSTEM\CurrentControlSet\Control\Class\{4d36e96b-...}` (keyboard) / `{4d36e96f-...}` (mouse), `UpperFilters` + `LowerFilters` | both empty — this is the classic driver keylogger slot |
| Global DLL injection | `AppInit_DLLs` + `LoadAppInit_DLLs` (both bitnesses), `AppCertDlls` | empty / 0 / key absent |
| Per-executable redirect | `Image File Execution Options\*\Debugger` and `VerifierDlls` | no key has either |
| Credential provider | `HKLM\SOFTWARE\Microsoft\Windows\CurrentVersion\Authentication\Credential Providers\{GUID}` → resolve CLSID → `InprocServer32` | every DLL Microsoft-signed under System32 |
| Security package (SSP) | `HKLM\SYSTEM\CurrentControlSet\Control\Lsa` `SecurityProviders`, `Authentication Packages`, `Notification Packages` | only the standard set, no third-party DLL |
| Logon UI hook | Winlogon `Shell`, `Userinit`, `Notify`, `GinaDLL`, `AppSetup`, `VmApplet` | `explorer.exe`, `userinit.exe`, nothing else |
| LSA protection | `RunAsPPL`, `RunAsPPLBoot` | 2 (enabled) |
| Shell load points | BHO, ShellExecuteHooks, ShellIconOverlayIdentifiers, print monitors, netsh helpers | all signed, no dangling keys |
| Clipboard/input polling | binaries in autostart paths | see section C |

Resolve every Credential Provider CLSID — the GUID list alone tells you nothing.
An extra provider pointing at a non-Microsoft DLL outside System32 is a genuine
credential-capture surface.

Read LSA values with `reg query` and quote the raw output. `Get-ItemProperty`
returned blanks for `SecurityProviders` and `Authentication Packages` on this
class of host, and blank output reads as "empty list" when it is actually a
query artifact — a false clean.

## B. The actual smoking gun is a copy, not a process

The most common desktop stealer needs no admin: it reads the browser's saved
credentials and cookies. Evidence of use looks like this:

- a copy of `Login Data`, `Local State`, `Cookies`, `Web Data`, `key4.db`,
  `logins.json`, `cookies.sqlite`, or a `leveldb` folder **outside** the browser
  profile directories — especially in `Temp`, `Downloads`, `C:\Users\Public`
- a `.zip`/`.rar`/`.7z` created recently in those locations with size > ~100 KB
- session-token files touched by something other than their owner (Discord
  `leveldb`, Steam `ssfn*`/`config.vdf`, Telegram `tdata`, `.ssh` keys,
  `.aws/credentials`, `.npmrc`, `.env`)
- an upload volume far exceeding download for a process that has no reason to
  upload (a connection-history database can answer this if the monitor keeps one)

A browser credential DB is *supposed* to be readable by the logged-in user; its
presence is not the finding. A **copy** of it in a staging directory is.

## C. String-level capability scan

For candidate binaries (scheduled-task actions, Run-key targets, recent exes in
Temp/Downloads, service binaries outside System32), read the bytes and search
ASCII **and** UTF-16 for:

```
SetWindowsHookEx  WH_KEYBOARD_LL  WH_KEYBOARD  GetAsyncKeyState
GetKeyboardState  GetClipboardData  AddClipboardFormatListener
MiniDumpWriteDump  CryptUnprotectData  LsaEnumerateLogonSessions
CredEnumerate  CredRead  SamQueryInformationUser
'Login Data'  'Local State'  'key4.db'  'cookies.sqlite'  leveldb  Discord
```

Classify the matches:

1. **Signed vendor binary, match explainable by function** — expected. Remote
   control, screen automation, accessibility and password managers all match.
2. **Signed vendor binary, match NOT explainable** — read the version resource,
   say what the product claims to be, and flag it.
3. **Unsigned binary with credential or keylog strings** — escalate.

Known-legitimate input-API holders to name explicitly so they are not reported
as threats: screen-automation drivers, remote-support agents (TeamViewer),
process explorers (Sysinternals), and any accessibility tool. Their capability
is the product.

## D. What you cannot conclude without elevation

Report as `blocked`, never as clean and never as a finding:

- `Get-BitLockerVolume`, `manage-bde -status`
- `Confirm-SecureBootUEFI` (the registry `UEFISecureBootEnabled` value is readable
  but the firmware state is not)
- `HKLM\SECURITY\Policy\Secrets` (autologon secret presence)
- `winrm enumerate`, Defender exclusions
- handle enumeration into `lsass`

Offer the elevation step; do not guess the value.

## E. Privilege context that changes severity

`ConsentPromptBehaviorAdmin=0` with `PromptOnSecureDesktop=0` means elevation is
silent: any process running as the user becomes administrator with no dialog.
That turns a user-writable service binary into a direct SYSTEM path, because
there is no human checkpoint in between. When silent elevation is present, rank
ACL findings much higher than you otherwise would.

Also check `SeDebugPrivilege` / `SeTcbPrivilege` holders via
`secedit /export /areas USER_RIGHTS` — a non-admin, non-service account holding
SeDebugPrivilege can read any process memory, which is credential theft by
definition.
