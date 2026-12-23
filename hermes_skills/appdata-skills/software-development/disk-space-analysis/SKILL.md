---
name: disk-space-analysis
description: Find what fills a drive and clean it safely.
version: 1.0.0
author: Hermes Agent
license: MIT
platforms: [windows]
metadata:
  hermes:
    tags: [disk, space, cleanup, storage, scan]
    category: software-development
---

# Disk space analysis & safe cleanup (Windows)

Find what is consuming a drive and identify what can be removed safely, using an
existing SpaceMonger scan (`.sm` file) or a fresh threaded enumeration with
`scripts/du_scan.py`. The
user expects: a ranked list of the biggest consumers, a clear verdict on each
candidate (safe / needs config change / don't touch), and no destruction of
anything that is not clearly disposable.

## When to use

- "What's taking up space?" / "disk full" / "clean up my drive".
- User hands you a scan file (e.g. SpaceMonger `myscan.sm` on the Desktop).
- You need to verify a specific huge file found in a scan (e.g. `userdata.img`,
  `dedicateddump.sys`, `MEMORY.DMP`).

## Workflow

1. **Get a size picture.** If the user provided a `.sm` scan, parse it (see
   `scripts/sm_aggregate.py`, which streams the XML and prints per-top-level
   folder physical sizes + old-file counts). If not, enumerate with
   `scripts/du_scan.py` — threaded, reparse-point safe, read-only, budgeted:
   ```bash
   python scripts/du_scan.py "C:/Users/<u>/AppData/Local" 300   # children, sorted
   python scripts/du_scan.py @C:/path/to/pathlist.txt 360       # many roots at once
   ```
   **On a multi-TB drive, do not run one serial recursive measure.** A single
   `os.walk` of ~1.5 TB of files runs past the tool timeout, returns nothing,
   and takes the whole turn down with it. Split the drive into ~8 areas
   (AppData\Local, AppData\Roaming, user dot-dirs, user visible folders,
   Program Files + WindowsApps, C:\Windows, C:\ProgramData, other root
   folders including WSL), dispatch one subagent per area, and give every one of
   them the same `du_scan.py` path plus a `@pathlist.txt` when the area is a
   long list of folders. Identical tooling across children is what makes the
   returned numbers comparable and summable; rows marked PARTIAL are lower
   bounds, so say so instead of re-running them.
2. **Confirm the big fish.** For the top consumers, verify what they actually
   are before recommending anything: check registry config (e.g.
   `CrashControl\DedicatedDumpFile`), known emulator/SDK locations
   (`C:\Users\<u>\.android\avd\...\userdata.img`, and Google Play Games'
   AVD under `AppData\Local\Google\Play Games\...\avd\userdata.img`), and
   whether the path is a system-managed reservation vs user data.
3. **Classify each candidate with `references/windows-cleanup-targets.md`** —
   the decision table tells you which objects are safe to delete directly, which
   need a config change + reboot, and which must never be touched.
4. **Report a ranked table** (folder/file, size, verdict, how to free it).
   Lead with the single biggest win and the total that would be freed. Do not
   delete anything without an explicit user go-ahead.

## Pitfalls

- **SpaceMonger `.sm` files are XML, not binary — and the XML is malformed.**
   The export uses BOTH negative character references (`&#-NNN;`) and unknown
   entities / bare ampersands, so `xml.etree.ElementTree.iterparse` dies with
   "not well-formed (invalid token)" tens of millions of elements in if you
   sanitize only one kind. Sanitize the stream on read with two rules: replace
   `&#-\d+;` with a placeholder, AND rewrite any `&` that is not a legal entity
   (`&amp;|&lt;|&gt;|&quot;|&apos;|&#\d+;|&#x[0-9a-fA-F]+;`) to `&amp;` (see
   the `CleanStream` class in `scripts/sm_aggregate.py`). A full-drive scan is
   ~1 GB+ of XML, so stream it — never `read()` the whole file into memory.
- **Aggregate by the FULL reconstructed path, then roll up to the first
   segment** — bucketing by directory basename fabricates phantom "top-level"
   folders (e.g. `models`, `objects`, `globalStorage`) that do not exist at the
   drive root, and the whole report misleads. Reconstruct each file's ancestor
   path from the dir stack (validated by locating a known deep file), group by
   full path, then sum to the first path segment for the top-level table.
- **Virtual disk images are usually SPARSE.** Emulator `userdata.img` and VM
   images often report a logical size 10x their physical allocation — judge and
   report by `psize` (physical), or you will overstate the win and the user may
   delete a whole emulator to reclaim a fraction of what it looked like.
- **But WSL `ext4.vhdx` images frequently are NOT sparse**, and deleting files
   inside a distro returns nothing to the Windows drive until the image is
   compacted. Judge a WSL image by `fsutil file layout` (Size vs Allocated Size),
   audit every image on the disk — including ones under `C:\WSL\` that the app
   does not list — and identify orphans as the vhdx no `BasePath` in
   `HKCU\Software\Microsoft\Windows\CurrentVersion\Lxss` points at. Full
   procedure, compaction commands and the `du -x` gotcha:
   `references/wsl-and-vhdx-audit.md`.
- **Never `du` a whole Linux root without `-x`.** Run inside WSL, a plain
   `du -h /` follows `/mnt/c` into the Windows drive and reports the host's
   hundreds of GB as Linux usage, pointing the cleanup at the wrong thing.
- **OneDrive placeholder files are cloud pointers, not local files.** Deleting a
   placeholder locally syncs the deletion to the cloud — you lose the remote copy.
   A folder can hold tens of thousands of files and ~25 GB logical while using only
   ~0.26 GB on disk. Never recommend wiping an OneDrive folder to reclaim space;
   check the true local allocation (`du -sh`) first, and to free space use OneDrive's
   "Free up space" (Files On-Demand converts full copies to placeholders — the cloud
   keeps everything).
- **Junction folders report the parent's whole size.** `AppData\Local\Application Data`, `Local Settings`, `My Documents`, `Documents and Settings` and `Recent` are reparse points back to a real folder, so a scan that follows them shows a child the size of the entire parent (a 410 GB phantom inside a 420 GB tree) and roughly doubles the total. Test `os.lstat(p).st_file_attributes & stat.FILE_ATTRIBUTE_REPARSE_POINT` before counting, and treat "child ≈ parent total" as an unfollowed junction until proven otherwise. When a subagent's numbers disagree with your own scan, re-measure that one path yourself before quoting either.
- **Re-measure right before you delete, and account per step.** Between the scan and the cleanup something else can free the same space — agent caches rotate, the host app runs its own housekeeping, another thread cleans in parallel. Read free space with `GetDiskFreeSpaceExW` before and after each deletion, record the target's size at the moment of removal, and report "freed by my deletions" separately from "had already changed". Never present the whole delta as your work; saying so plainly is cheaper than being caught.
- **Use physical size (`psize`), not logical (`lsize`), for cleanup decisions** —
   logical size ignores allocation overhead and sparse files.
- **`Test-Path` lies about locked files.** A kernel-held file (e.g. the
   dedicated crash-dump) reads as "does not exist" even though it is present;
   confirm existence via `Get-ChildItem <parent> -Force`.
- **Some big files are config-managed, not junk.** `C:\dedicateddump.sys` is a
   Windows crash-dump reservation — clearing the registry value alone does not
   free it until the next reboot (see the decision table). Never tell the user
   to "just delete" a system-managed file without the config step.
- **Don't trust the scan file's age.** Check the `.sm`'s own timestamp before
   reporting sizes; a stale scan understates current state.
- **SpaceMonger hierarchy lives in `<sm:dir name="…">` blocks, not in the
   `<sm:dirfile>` entries.** One `.sm` variant lists every child as a
   self-closing `<sm:dirfile name=… psize="0"/>` (names/files only, size 0) and
   puts the real subtree in a following `<sm:dir name="…"><sm:children>…` block.
   Build the ancestor stack from `<sm:dir>` start/end, or every file collapses
   into a single bogus bucket (`rootfiles`, or one folder summing to exabytes).
   Parse with `lxml.etree.iterparse(events=('start','end'), recover=True,
   huge_tree=True)` — that variant is well-formed and does not need entity
   sanitizing, unlike the malformed one above.
- **Hardlink-heavy system paths inflate the whole-disk total to absurd values.**
   A directory like `ProgramData/Microsoft/Windows` (WinSxS) can report hundreds
   of PB because SpaceMonger counts each hardlink reference. Use the per-folder
   RANKING to find consumers; do not quote the summed total or judge a system
   path by it.
- **Bulk-deleting a huge tree (hundreds of thousands of files, tens of GB)
   outruns the tool timeout.** A synchronous `rd /s /q` or `shutil.rmtree` on an
   870k-file dir gets killed at the 5-minute `execute_code` limit mid-delete and
   loses the whole call's output. Spawn it DETACHED and return immediately, then
   poll `shutil.disk_usage` to watch it drain:
   ```python
   import subprocess
   flags = 0x00000008 | 0x00000200 | 0x08000000  # DETACHED_PROCESS|CREATE_NEW_PROCESS_GROUP|CREATE_NO_WINDOW
   subprocess.Popen(['cmd','/c','rd','/s','/q', path], creationflags=flags,
                    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
   ```
   The child keeps deleting after the Python cell returns; re-check free space in
   later calls. Locked/in-use files are skipped automatically (partial delete),
   so this is safe even while agents are running.

## Recurring guard instead of repeat cleanups

One-off reclaim on an agent host refills, because each agent session clone is a
full 1.5-1.8 GiB checkout and nothing prunes them. Ship a cron janitor, not
another manual `du`.

`gx10-c9b9` (192.168.2.52, user eaguiar2015) runs `~/bin/disk_guard.sh` daily at
04:17, logging `~/disk_guard.log`. It prunes stale worktrees, gc's the main repo
when `.git` passes 25 GiB, and dumps top consumers when `/` passes 92%.

Rules that made it safe:

- **Gate every deletion on three independent proofs** — no modified tracked
  files, HEAD fully contained in `origin` (`git rev-list --count HEAD --not
  --remotes` == 0), and no live process cwd inside the tree. Recency ("no file
  outside `.git` touched in 24h") is the fourth gate; skip any one and you will
  delete an agent's only copy of a branch.
- **Never gate on `git stash list` in a worktree.** Stashes live in the shared
  common dir, so every worktree reports the parent repo's stashes and the gate
  refuses everything forever. Use per-worktree state (`status`, `HEAD`) only.
- **Protect session-state roots by regex, not by keeping them out of the scan.**
  `.copilot/`, `.gemini/`, `.config/superpowers/`, `.kilo/`, `.kb/`, `.gha-wt/`,
  `strata-models`, `.local/share/strata`, `actions-runner*` must be refused even
  if they pass every safety gate.
- **Defer `git gc --prune=now` when `.git` holds a live `*.lock`.** Hosts with
  jobs every 20-30 min never have a quiet hour; a prune racing an in-flight
  commit can drop objects a transaction has written but not yet referenced.
- **Verify a janitor with throwaway probes, one per gate** — clean+pushed (must
  be removed), dirty, unpushed, in-use, protected (must all be kept). A run that
  legitimately deletes nothing proves only that it did not crash.
- **Measure gc by object counts** (`git count-objects -vH`), not `du -sm`: a
  1 MB-rounded `.git` size hides a 21-loose-objects-to-0 repack.

## Support files

- `scripts/du_scan.py` — threaded, reparse-safe, read-only sizer. Children mode
   (`du_scan.py <dir> <budget_s>`) or list mode (`du_scan.py @pathlist.txt
   <budget_s>`); marks budget-limited rows PARTIAL. The one to hand every
   parallel subagent so their numbers agree.
- `references/wsl-and-vhdx-audit.md` — auditing WSL images on the C: drive: registry →
   BasePath → image, fsutil allocation, `du -x` inside a distro, orphan images,
   compaction order of safety.
- `scripts/sm_aggregate.py` — stream-parses a SpaceMonger `.sm` XML scan,
   sanitizes malformed entities, and prints per-top-level-folder physical sizes
   plus old-file (>180 d) counts.
- `references/windows-cleanup-targets.md` — decision table for common large
   Windows objects: safe to delete / needs config+reboot / never touch.
- `references/git-worktree-and-bundle-cleanup.md` — auditing and removing stale git
   worktrees without losing unique commits: attribution via the `.git` gitdir file,
   three-proof audit, thin-bundle backup and restore (clone remote first, then fetch
   the bundle), bundle-completeness checks, no parallel git on one repo.
