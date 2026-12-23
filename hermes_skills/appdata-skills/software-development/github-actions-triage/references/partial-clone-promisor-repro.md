# Partial-clone promisor fetch failures — local reproduction & repair

Signature of the failure: a workflow merge dies with `fatal: could not fetch <sha> from promisor remote` or `upload-pack: not our ref <sha>`. Mechanism: `actions/checkout` uses `filter: blob:none`; during `git pull` git lazily requests missing objects by id, and when origin/main advances mid-merge the remote answers "not our ref", aborting the merge before attempt 1.

## Reproduce locally

- **`git daemon` is required — plain `file://` clones ignore `--filter`** ("filtering not recognized by server, ignoring") and download all objects, so you never hit the lazy path. Start `git daemon --reuseaddr --export-all --enable=upload-pack --port=<N> <base>`; set `uploadpack.allowFilter=true` on the bare remote; force protocol v2 client-side: `git -c protocol.version=2 clone --filter=blob:none <git://url>`.
- Verify the partial clone actually took: `objects` present should be the commit/tree count, not blobs; `git config --get remote.origin.partialclonefilter` should print `blob:none`.
- **Simulate the missing/stale object:** stop the daemon (Windows holds an open handle on the object file, so `os.remove` fails with Access denied — use `cmd /c del /f /q <path>`), delete the object file under the bare remote's `objects/xx/<rest>`, restart the daemon, then `git cat-file -p <rev>:<path>` in the client reproduces the exact `could not fetch ... from promisor remote` error.

## Candidate repairs (measured)

- **`git fetch --refetch --filter=blob:none origin main` before the merge fixes it** — re-negotiation restores a consistent promised set and the subsequent merge succeeds even when the remote lacks the object. It fetches commits+trees, not blobs, so cost is bounded by history size, not blob payload (~0.4 s on a 2-commit reproduction).
- **`git fetch --no-filter origin main` does NOT help**: on an already-fetched ref it adds 0 objects, so promised blobs stay unresolved and the merge still dies. Do not choose it.
- Land the refetch as the first step of the retry loop (after any stash), not inside it, and keep the merge's existing attempt counters intact.
