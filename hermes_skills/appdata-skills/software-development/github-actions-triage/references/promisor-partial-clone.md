# Partial-clone promisor fetch failures: reproduce and repair

GitHub Actions workflows that checkout with `fetch-depth: 0` + `filter: blob:none` (a 19 GB .git
cannot be cloned whole) hit `fatal: could not fetch <sha> from promisor remote` / `upload-pack:
not our ref <sha>` during a `git pull`-style merge. The merge lazily requests missing objects by id
from the promisor remote; when `origin/main` advances mid-merge, the remote no longer advertises the
requested object and the merge aborts. Retrying costs a 20-190 s backoff and burns one of the four
push attempts.

## Reproduce it locally (deterministic)

Local clones IGNORE `--filter` (warning: filtering not recognized) — plain `git clone <path>` cannot
reproduce promisor behavior. You need a real server over `git://`:

1. Init a bare remote and enable filtering on the server side:
   ```
   git init --bare remote.git
   git -C remote.git config uploadpack.allowFilter true
   # leave uploadpack.allowAnySHA1InWant unset — matches GitHub refusing unadvertised objects
   ```
2. Seed one commit with a non-trivial blob, then start `git daemon`:
   ```
   git daemon --reuseaddr --export-all --enable=upload-pack \
     --base-path=<parent> --port=9419 --listen=127.0.0.1 <parent>
   ```
3. Clone with the filter (must force protocol v2, else the daemon advertises no filter):
   ```
   git -c protocol.version=2 clone --filter=blob:none --no-checkout git://127.0.0.1:9419/remote.git partial
   # verify: git -C partial config remote.origin.partialclonefilter -> blob:none
   ```
4. Advance the remote with a NEW blob, fetch it into the partial clone (promises the blob, does
   not download it), then delete that blob object from the REMOTE's store (`cmd /c del /f /q
   <remote>/objects/<ab>/<rest>`) and restart the daemon — simulates the remote no longer serving it.
5. The lazy fetch now fails with the exact production error:
   ```
   git -c protocol.version=2 cat-file -p <sha>:new.bin
   # fatal: could not fetch <blob-sha> from promisor remote
   ```

## Candidate repairs (measured)

- **`git fetch --no-filter origin main` — does NOT fix.** On an already-fetched ref it adds 0
  objects (no re-download), so the merge still needs the missing object. Rejected.
- **`git fetch --refetch --filter=blob:none origin main` — fixes.** Re-negotiates the whole
  advertised set; the subsequent `git merge origin/main` succeeds even when the object is absent
  from the remote. Cost ~0.4 s on a 2-commit reproduction (fetches commits+trees, not blobs, so it
  scales with history size, not blob payload).

## Where to land the repair

Insert the refetch as the FIRST step of the merge phase, right after the stash and BEFORE the retry
loop:

```
git fetch --refetch --filter=blob:none origin main 2>&1 || {
  echo "::warning::pre-merge refetch failed (will retry in loop)"
}
```

This kills the `partial-clone-promisor` failure class before attempt 1. Do not raise
`PUSH_MAX_ATTEMPTS` or shorten the 20 s floor — that is the safety net for genuine ref-lock races.
Do not reclassify a promisor merge failure as a `push_collisions` ref-lock race; they are different
classes with different fixes.
