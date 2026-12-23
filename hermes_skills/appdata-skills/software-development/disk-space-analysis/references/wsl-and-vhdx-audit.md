# WSL disk images on Windows - real allocation, and what is reclaimable

A WSL distro is one `ext4.vhdx` file. Freeing space *inside* Linux does not
shrink that file, so a "low on space" complaint is often about images far larger
than their live contents. Audit the images first, the filesystems second.

## 1. Enumerate distros and the image each one uses

```bash
wsl.exe -l -v
reg query "HKCU\Software\Microsoft\Windows\CurrentVersion\Lxss" /s /v BasePath
```

The registry lists every registered distro with its `BasePath`; the
`ext4.vhdx` next to it is that distro's disk. **Any large `ext4.vhdx` that no
`BasePath` names is an orphan** - nothing boots from it. Confirm no other hive
claims it (`HKLM\SOFTWARE\Microsoft\Windows\CurrentVersion\Lxss` normally
holds only NAT/plugin settings, not distro paths) and that the folder holds no
other files, then report it as a direct reclaim with its exact byte count.

Images often sit outside `%LOCALAPPDATA%\Packages\...`: manually imported or
older distros live under `C:\WSL\<name>\ext4.vhdx`, while a Store-installed one
lives under `AppData\Local\Packages\CanonicalGroupLimited.Ubuntu_*\LocalState`.
Measure every one you find, not just the distro the app lists.

## 2. Get true allocation, not logical size

```powershell
fsutil file layout "C:\WSL\VHDX\ext4.vhdx" | Select-String "Size"
```

`fsutil file layout` prints both **Size** and **Allocated Size**. When the two
match the image is fully allocated and costs that much on C: - a non-sparse
dynamic VHDX never gives blocks back on delete. `fsutil sparse queryflag <file>`
says `This file is NOT set as sparse` for those.

Do not rely on `du` on the containing folder from an MSYS shell: on `C:\WSL` it
commonly prints `Access is denied` and says nothing about allocation.

## 3. What is inside a distro

```bash
wsl.exe -d <Distro> -e df -h /                 # live usage vs the virtual size
wsl.exe -d <Distro> -e bash -lc "du -xhd1 / | sort -h | tail -20"
wsl.exe -d <Distro> -e bash -lc "du -xhd1 /root /home /var | sort -h | tail -30"
```

`-x` keeps the walk on the ext4 root; without it the scan follows `/mnt/c` into
the whole Windows drive and reports the host's files as Linux usage. On an agent
host expect several `actions-runner-*/_work` checkouts under `/root`, model
blobs under `/root/models`, and caches under `/root/.cache` (`uv`, `pip`,
`ms-playwright`, `puppeteer`) plus `/var/cache/apt`.

## 4. Reclaiming, in order of safety

1. **Orphan image** - remove the file. Nothing references it; this is the only
   reclaim that needs no distro work at all.
2. **Unused distro** - `wsl --unregister <Distro>` drops the image outright.
   Read `/home/*` first and name whose data would go, because it is somebody's
   files, not a cache.
3. **Keep the distro, shrink the image** - clean inside the distro first (apt
   cache, `~/.cache/uv`, `~/.cache/pip`, stale CI workspaces), then
   `wsl.exe --shutdown` and compact the vhdx: `Optimize-VHD -Mode Full` when the
   Hyper-V module is present, otherwise `diskpart` **compact vdisk**. WSL 2.0+
   can also self-trim with `wsl --manage <Distro> --set-sparse true`; older
   builds reject the flag with `Unknown key 'wsl2.sparseVHD'`, so fall back to
   diskpart.
4. **Leave `wsl-swap.vhdx` alone** unless `.wslconfig` is checked - it is
   recreated at its configured size and the space simply comes back.

## 5. Confirming and removing a dead distro

A whole distro is somebody's files, so prove it is dead before unregistering, then
name what goes:

```bash
wsl.exe -d <Distro> -e bash -lc "find /home -xdev -type f -newermt '2026-10-01' | wc -l; \
  find /home -xdev -type f -printf '%TY-%Tm-%Td\n' | sort | tail -1"
wsl.exe -d <Distro> -e bash -lc "du -xhd1 /home /root | sort -h | tail -12"
```

Zero files newer than the cutoff plus a year-old newest mtime, and a home holding
re-downloadable material (model checkouts, training envs, runner workspaces) rather
than documents, is a defensible "this is dead weight" — say what it contains and
let the person say go, because the next command is irreversible:

```bash
wsl.exe --terminate <Distro>
wsl.exe --unregister <Distro>          # deletes the vhdx outright
wsl.exe -l -v                          # confirm the entry is gone
```

Then remove the leftover now-empty `C:\WSL\<name>` folder and re-read free space —
it should jump by the image's **allocated** size, not its content size. A distro can
hold 272 GB of files in a 259 GB image, so quote the image size as the win.

`wsl.exe` writes UTF-16: parsing its stdout in Python needs
`out.decode("utf-8", "ignore").replace("\x00", "")`. `bytes.decode` takes only
`(encoding, errors)` — a third positional raises `TypeError`, which silently kills
the rest of a cleanup cell after the delete already ran.

## 6. Reporting

Give the total across all images as one number ("529 GB in WSL images"), then the
breakdown: distro, image size, live usage inside, and the top three folders in
each. State plainly that deleting inside a distro returns nothing to C: until the
image is compacted - otherwise the person cleans 20 GB of caches, sees no change
in the drive, and concludes the cleanup failed.
