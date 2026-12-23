# Vulnerable-driver and kernel attack-surface triage (Windows)

For "which of these kernel drivers are dangerous / do we need them / is Secure
Boot protecting us". Covers BYOVD triage, Microsoft's blocklist, and the Secure
Boot pre-flight that decides whether enabling it can brick the boot.

## 1. Separate the three questions, because the user conflates them

| Question | Answered by |
|---|---|
| Is the driver *loaded*? | `Win32_SystemDriver` state, or `sc query` when WMI omits it |
| Does it expose a kernel primitive? | its import table + device object (see §2) |
| Is anything *using* it? | open handles on `\Device\<name>` (see §3) |

Only the third answers "can we remove it". Answering the first two and jumping
to a removal recommendation is how a working fan curve or RGB stack gets broken.

## 2. Grade a driver from its imports, not its reputation

Parse the PE import directory (or read it out of the dump's `lm` block) and look
for the primitive classes:

| Import | Primitive |
|---|---|
| `MmMapIoSpace` / `MmUnmapIoSpace` | map an arbitrary **physical** address into kernel VA |
| `KeBugCheckEx` | crash the box on demand |
| `ZwCreateKey` / `ZwSetValueKey` | write arbitrary registry keys as SYSTEM |
| `DeviceIoControl` + own device object | a user-reachable IOCTL surface |
| `__inbyte`/`__outbyte`, RDMSR/WRMSR intrinsics | raw port I/O or MSR access |

A driver that maps physical memory with **no caller authentication** is the whole
BYOVD technique, whatever its vendor pedigree. That is a capability statement,
not an accusation: signed vendor I/O drivers are benign by intent and dangerous
by primitive.

Check the device object name in strings (`\Device\X`, `\DosDevices\X`) — that
name is the handle a user-mode process must open to reach the IOCTLs.

## 3. Find the consumer before removing anything

Non-elevated `handle64` cannot see another service's handles and returns an empty
result that reads like "nobody uses this". Run it elevated, and resolve the
owning process by walking **backwards** to the nearest `pid:` header line, because
the handle line itself does not carry the PID:

```powershell
$h = '<Sysinternals>\handle64.exe'
& $h -accepteula -nobanner -a 2>$null | Out-File $raw -Encoding UTF8 -Width 400
# then, in Python: track the last line matching '^(.*?)\s+pid:\s*(\d+)' as the
# current owner while scanning for '\Device\<name>'
```

This is what converts "IOMap64 might be needed for fan control" into "IOMap64 is
held by exactly one process, and fan control runs through a different device".
A zero-access `(---)` handle still counts: it proves something opened the device
object, which is enough to say the driver has a consumer.

Then trace the consumer back to what launches it. The launcher is usually a
scheduled task, not a service — disabling one task can retire a driver without
touching any service the user depends on.

## 4. Microsoft's vulnerable-driver blocklist does far less than it sounds

Verify state before either trusting or dismissing it:

```powershell
Get-ItemProperty 'HKLM:\SYSTEM\CurrentControlSet\Control\CI\Config' |
  Select VulnerableDriverBlocklistEnable          # 1 = on
Test-Path 'C:\Windows\System32\CodeIntegrity\driversipolicy.p7b'   # the real path
Get-CimInstance -Namespace root\Microsoft\Windows\DeviceGuard `
  -ClassName Win32_DeviceGuard | Select CodeIntegrityPolicyEnforcementStatus  # 2 = enforced
```

- **The policy file lives in `System32\CodeIntegrity\`, not `System32\drivers\`.**
  Probing the wrong directory yields "blocklist missing" on a machine where it is
  present and current — a false negative that gets reported as a finding.
- **It is a hash list of already-abused samples, not a capability filter.**
  `VulnerableDriverBlocklistEnable=1` with enforcement on will happily load ASUS,
  Kingston, WhirlwindFX and RGB vendor I/O drivers, because those specific builds
  are not on it. "Blocklist is enabled" is not evidence of protection, and an
  exact-hash miss is why a CVEs-bearing driver is still running. Say that plainly
  instead of implying the OS is defending itself.
- Drivers newer than the blocklist build cannot be on it at all. Compare the
  `.p7b` mtime against the driver's file version date.

## 5. Neutralise with `Start=4`, never by deleting a live image

Setting `Start=4` (Disabled) is the correct move for every driver that is still
mapped or that a vendor service may re-enable. Keep the service key and the
`.sys` so the reversal is one registry value. This applies to security-adjacent
disables too: anti-cheat, capture drivers, emulator hypervisors, RGB mappers.

Two behaviours that surprise people:

- **A boot-start driver (`Start=0`) stays resident until reboot** even after its
  key is deleted, and `Get-CimInstance Win32_SystemDriver` keeps reporting it
  Running. Report "key gone, image resident until reboot", not a failed removal.
- **An uninstaller may demote rather than delete.** A product uninstall can leave
  two of three driver keys removed and the third at `Start=4` with the `.sys`
  still on disk. Re-enumerate after the uninstall instead of believing the
  "uninstalled" status.

For the file itself, delete it when free, else queue it via
`PendingFileRenameOperations` (`\??\C:\path.sys` then an empty string).

## 6. Secure Boot pre-flight before you propose enabling it

**Windows 11 requires Secure Boot *capability* (UEFI + TPM 2.0) at install, not
enforcement afterwards.** `Confirm-SecureBootUEFI` returning `False` on a healthy
Windows 11 machine is normal, not a broken install. Read the real state:

```powershell
Confirm-SecureBootUEFI                              # False
(Get-ItemProperty 'HKLM:\SYSTEM\CurrentControlSet\Control\SecureBoot\State').UEFISecureBootEnabled  # 0
Get-ComputerInfo -Property BiosFirmwareType         # Uefi
Get-SecureBootUEFI -Name SetupMode                  # 00 = User Mode; 01 = Setup Mode
Get-SecureBootUEFI -Name PK                         # enrolled = keys are ready
```

`UEFISecureBootEnabled=0` with `SetupMode=00` and a PK enrolled means it is
simply switched off in firmware — one toggle away, not a re-keying exercise.

**What it can and cannot break.** Secure Boot gates the boot chain and
**boot-start (`Start=0`) drivers only**. System-start (`Start=1`) and lower are
governed by kernel-mode code signing and HVCI, which are independent. So the
pre-flight is an enumeration of boot-start drivers and their signer issuers:

```powershell
Get-CimInstance Win32_SystemDriver | ? StartMode -eq 'Boot' | % {
  $p = $_.PathName -replace '^\\\?\?\\','' -replace '^\\SystemRoot\\','C:\Windows\'
  $s = Get-AuthenticodeSignature $p
  [pscustomobject]@{ Name=$_.Name; Status=$s.Status
    Issuer=($s.SignerCertificate.Issuer -split ',')[0] }
} | Group-Object Issuer | Sort-Object Count -Descending
```

Every boot-start driver chaining to a Microsoft CA (Production PCA,
Third Party Component CA, ELAM publisher) means the toggle is safe. A
non-Microsoft issuer among **boot-start** drivers is the one real risk set —
remove or demote that driver first. A non-Microsoft issuer among *system-start*
drivers is not a Secure Boot risk at all.

Also require: BitLocker off or the recovery key in hand (a Secure Boot change can
trigger a recovery prompt), and state that the failure mode is "will not boot",
not "random crashes" — Secure Boot has no presence in the runtime fault path, so
it cannot be the cause of intermittent shutdowns.

## 7. Answer the "useless product" question with evidence, not archeology

Installed-but-orphaned vendor software is the common case (RGB suites for
hardware that was replaced, backup tools that were uninstalled, emulator
hypervisors after the IDE is gone). Prove it with three independent facts before
recommending removal: the product is not in the uninstall registry, the hardware
it targets is absent (`Win32_PhysicalMemory`, disk models), and nothing holds its
device object. Conversely, an install key present means the product IS installed
and its drivers are live — do not call them stranded leftovers.
