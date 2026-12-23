# Reproducing a partial-clone promisor merge failure locally

Use this when a CI run's first push attempt dies inside `git pull` with a promisor fetch error and you
need a deterministic local reproduction to test a fix before touching the workflow.

## The failure signature

In a workflow that checks out with `actions/checkout` + `fetch-depth: 0` + `filter: blob:none`, `git pull`
merges lazily: git requests missing objects by id from the promisor remote mid-merge. When origin/main
advances between checkout and merge, the remote answers `upload-pack: not our ref <sha>` / `fatal: could
not fetch <sha> from promisor remote` and the merge aborts. It is a lazy-fetch race, not a competing-writer
push collision — `push_collisions` stays 0 while `merge_failure_causes` counts `partial-clone-promisor`.

## Why a plain local clone cannot reproduce it

`git clone` from a local path (and `file://` URLs) **silently ignores `--filter`** — the client prints
`warning: filtering not recognized by server, ignoring` and downloads every blob, so no promisor lazy-fetch
path exists. You need a real server that advertises filter support.

## Recipe (git daemon)

1. Create a bare remote and enable filter support on it:

   ```bash
   git init --bare remote.git
   git -C remote.git config uploadpack.allowFilter true
   ```

2. Start `git daemon` serving the parent dir (git:// protocol, protocol v2):

   ```bash
   git daemon --reuseaddr --export-all --enable=upload-pack \
     --base-path=<parent> --port=<port> --listen=127.0.0.1 <parent>
   ```

3. Client: partial clone `--filter=blob:none` with protocol v2:

   ```bash
   git -c protocol.version=2 clone --filter=blob:none --no-checkout git://127.0.0.1:<port>/remote.git partial
   ```

4. Advance the remote with a new blob, then in the partial clone fetch the new tip and record the blob's
   raw sha (`git rev-parse <tip>:new.bin`).

5. Delete that blob object from the REMOTE bare repo to simulate the remote no longer serving it:

   - Stop the daemon first — on Windows it holds a file handle on the object and deletion fails with
     `[WinError 5] Access is denied`; `cmd /c del /f /q <objpath>` works as a fallback.
   - Restart the daemon.

6. Now any path that needs the blob fails in the partial clone: `git cat-file -p <tip>:new.bin` or a
   `git merge origin/main` returns the exact `could not fetch <sha> from promisor remote` error.

## Verifying blob presence honestly

Check object presence with `git cat-file --batch-check --batch-all-objects` (raw shas). Do **not** probe
via a `<rev>:<path>` spec — resolving the path itself triggers the lazy fetch, so it reports the blob as
present (and may materialize it) even when it was absent.

## What the candidate repairs actually do

- `git fetch --no-filter origin main` on an already-fetched ref adds **0 objects** — it does not
  materialize blobs, so it is not a fix. (Verified.)
- `git fetch --refetch --filter=blob:none origin main` re-negotiates the advertised set; the subsequent
  merge succeeds (rc 0) even with the object missing from the remote. Cost ~0.4s on a 2-commit repro
  (commits+trees only, not blobs). This is the repair to land before the merge retry loop.
