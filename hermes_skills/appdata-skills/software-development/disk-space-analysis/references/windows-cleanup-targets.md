# Large Windows objects — cleanup decision table

Verdicts: **SAFE** = delete directly (with user go-ahead); **CONFIG+REBOOT**
= requires a config change and a reboot before removal; **NEVER** = do not
remove, or remove only with explicit user confirmation and full understanding.

| Object | Typical size | What it is | Verdict | How to free it |
|---|---|---|---|---|
| `C:\dedicateddump.sys` | tens of GB | Windows dedicated kernel crash-dump reservation (preallocated at boot; `CrashControl\DedicatedDumpFile`). Kernel holds an exclusive handle until shutdown. | CONFIG+REBOOT | Clear `DedicatedDumpFile=''` and `DumpFileSize=0` in `HKLM\SYSTEM\CurrentControlSet\Control\CrashControl` (PowerShell `Set-ItemProperty` — never `reg add` from bash), then delete via a SYSTEM scheduled task AtStartup (`cmd /c del /f /q "C:\dedicateddump.sys" & schtasks /Delete /TN <task> /F`). Never retry the delete live. |
| `C:\windows\MEMORY.DMP` | RAM-sized | Full kernel crash dump. | CONFIG+REBOOT | Remove via crash-dump settings (or a startup task if in use). Verify pagefile has room if you want dumps to keep working. |
| `C:\Users\<u>\.android\avd\<name>.avd\userdata.img` | 10–80 GB | Android emulator (AVD) data image — contains the emulated device's apps/data/state. | SAFE (conditional) | Only if the emulator/AVD is decommissioned; otherwise it destroys the emulated environment. Delete the whole AVD via the emulator UI, or delete the `.avd` folder + matching `.ini` in `~/.android/avd/`. |
| `C:\Users\<u>\AppData\Local\Google\Play Games\...\avd\userdata.img` | ~80 GB logical / ~8 GB physical | Google Play Games (Beta) PC emulator AVD data image (sparse file). | SAFE (conditional) | Only if Play Games unused; frees the PHYSICAL size (~8 GB), not the logical 80 GB. |
| `C:\Users\<u>\AppData\Roaming\Cursor\User\globalStorage\state.vscdb.bak-*` + `*.corrupted.*` | ~12 GB each, many rotate | Rotated SQLite state-DB backups and corrupted copies the AI editor leaves behind. | SAFE | Delete with Cursor closed; keep the live `state.vscdb` (which is the real state). |
| Emulator system-images under SDK | GBs | Per-API Android system images. | SAFE (conditional) | Keep the API levels you actually run; others can go via SDK Manager. |
| `%TEMP%` / `C:\Users\<u>\AppData\Local\Temp` | variable | Temp files. | SAFE | Delete contents (skip files in use). |
| Browser caches / `C:\Users\<u>\AppData\Local\Google\Chrome\User Data\Default\Cache` | GBs | Web caches. | SAFE | Clear via browser or delete cache dirs (browser closed). |
| Old installer caches (`C:\Users\<u>\Downloads`, `C:\ProgramData\Package Cache`) | variable | Download/installer leftovers. | SAFE (conditional) | Only with user confirmation — may be wanted for reinstall. |
| `C:\Windows\SoftwareDistribution\Download` | variable | Windows Update download cache. | SAFE (conditional) | Stop `wuauserv` first, clear contents, restart service. |
| `C:\Windows\Temp` | variable | System temp. | SAFE (conditional) | Delete contents; retry skipped in-use files. |
| `C:\Users\<u>\AppData\Local\hermes\cache\scratch` | up to ~30 GB / hundreds of thousands of files | Hermes per-task scratch: git worktree clones left by agent sessions. The advertised 24h auto-prune LAGS badly under heavy use — measured at ~30 GB of disposable clones while it was still nominally "managed." | SAFE | Do NOT assume "Hermes manages it, leave it." Confirm no agent turn is mid-write to it, confirm the clones are pushed/throwaway (they are re-derivable from origin), then delete it best-effort (`rd /s /q` spawned detached); verify free space before/after. This is often the single biggest reclaim on an agent host. |
| `C:\Users\<u>\AppData\Local\Temp\<agent-tool>` (e.g. `opencode`) | up to ~30 GB, hundreds of thousands of files | Agent/CLI scratch under %TEMP% — clients like opencode accumulate full session working trees here. A generic %TEMP% sweep skips locked files, so it is safe to delete even while the tool runs (locked files stay, the rest frees). | SAFE | Delete the subtree best-effort; running instances keep their own locked files. |
| `C:\Users\<u>\diag\hermes-backups-preupdate-*` | ~10–15 GB | One-shot Hermes pre-update backups (`dirs/` + `files/` + `REPORT.txt`). | SAFE | Delete once the update is verified healthy; it is a rollback snapshot, not live state. |
| `C:\Users\<u>\AppData\Local\hermes\cache\pruned` | variable | Hermes compacted-session dumps; may be held open by a live agent session. | CONDITIONAL | Do not delete while a session/agent is live; files can be locked. |
| Pagefile `C:\pagefile.sys` | RAM-multiples | Virtual memory. | NEVER | Managed by Windows; do not touch casually. |
| `C:\Users\<u>\.ollama` | 10–150 GB | Ollama local LLM weights. | SAFE (conditional) | Only if user doesn't need local models; remove models via `ollama rm`, or delete the dir after confirming no service needs it. |
| `C:\Users\<u>\Strata` | up to 200+ GB | Strata agent test/benchmark data + local weights. | SAFE (conditional) | Verify the test harness isn't in use; it was created for local-model benchmarking the user has stopped. |
| `C:\Users\<u>\.gemini` | ~30 GB | Antigravity framework app data (state/logs/sandbox/browser profile + Google oauth used by it). | SAFE (conditional) | Keep `config`/oauth creds and the live `antigravity/` core; delete `-ide`, `-backup`, `-browser-profile`, `tmp`, `logs`, `history` and >180-day-old files under `antigravity/`. |
| `C:\Users\<u>\AppData\Roaming\Cursor` | 50–100 GB | Cursor model cache / index / logs (VSCode fork). | SAFE (conditional) | Clear caches with Cursor closed; indexes rebuild. |
| `C:\Users\<u>\AppData\Local\npm-cache`, `pip`, `uv`, `rattler` | 5–15 GB each | Package-manager caches. | SAFE | `npm cache clean --force`, `pip cache purge`, `uv cache clean`. |
| `C:\Users\<u>\OneDrive` | 10–30 GB | Cloud-synced files. | SAFE (conditional) | Free local space via OneDrive Files On-Demand (keep in cloud). |
| `C:\Users\<u>\Downloads` | variable (hundreds of k old files) | Downloaded files. | SAFE (conditional) | Only with user confirmation; sort by age/size first. For installers, the safe cut is `.exe/.msi/.dmg/.msix` over 50 MB and older than ~30 days — keep anything installed this week, exam browsers (LockDown), and project archives (`.zip` of a repo). |
| `C:\actions-runners`, `C:\tmp`, `C:\ChromeDebugProfile` | up to 40 GB | Old runner installs + temp/debug leftovers. | SAFE (conditional) | Confirm runners are decommissioned; delete after verifying no scheduled jobs use them. |
| `C:\Users\<u>\AppData\Local\hermes\cache` (with `\kanban`, `\installs`) | 1–120 GB | Agent-runtime caches: delegated transcripts, pruned session dumps, kanban work items, per-version installs. | SAFE (conditional) | The app rotates it by itself; if a manual clear is needed, skip `scratch\` and anything a live turn is writing, and never clear it mid-run. |
| `C:\ProgramData\IObit\Driver Booster\Backups` and `\Download`, `IObit\Software Updater` | 2–10 GB | Downloaded drivers, pre-update backups, updater installer cache. | SAFE | Delete the folder contents; the app re-downloads on demand. |
| Orphan `C:\WSL\...\ext4.vhdx` (no `BasePath` in the Lxss hives) | tens–hundreds of GB | WSL image nothing boots from. | SAFE | Delete the file; see `wsl-and-vhdx-audit.md` for proving it is unowned. |
| `C:\Windows\WinSxS` | GBs–tens of GB | Component store. | NEVER | Use `Dism /Online /Cleanup-Image /StartComponentCleanup` — never delete manually. |
| `C:\hiberfil.sys` | ~RAM | Hibernation file. | CONFIG | Only via `powercfg /h off` (disables hibernation) — never manual delete. |

## Verification habits

- Always confirm a candidate's exact role before recommending (registry keys,
  emulator config, service). A filename alone is not proof of what it is.
- `Test-Path` returns False for kernel-held files even when they exist — use
  `Get-ChildItem <parent> -Force` to check existence.
- Report size in GiB and the total that would be freed. Lead with the biggest
  single win.
- Never delete anything without explicit user go-ahead.
