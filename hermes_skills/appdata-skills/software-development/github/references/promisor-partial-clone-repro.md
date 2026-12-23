# Reproducing partial-clone promisor fetch failures

## When to Use

Use when a `filter: blob:none` (partial) clone fails during merge/pull with `fatal: could not fetch <sha> from promisor remote` or `fatal: remote error: upload-pack: not our ref <sha>`, and you must reproduce it deterministically before choosing a fix.

## Key facts (measured)

- Local clones IGNORE `--filter`: cloning from a local path or even a `file://` URL prints `warning: filtering not recognized by server, ignoring` and materializes everything — you cannot reproduce promisor behavior there. You need a server that advertises filter support: `git daemon` with `--enable=upload-pack` and `uploadpack.allowFilter=true` on the bare repo, plus protocol v2 on the client (`git -c protocol.version=2 clone --filter=blob:none`).
- With a filter-capable server, `--filter=blob:none` leaves blobs absent locally (only commits/trees present — verify with `git cat-file --batch-check --batch-all-objects | wc -l`); the partial clone is real. Confirm the config: `git config --get remote.origin.partialclonefilter` → `blob:none`.
- Simulate the remote losing a promised object (GitHub's "not our ref") by deleting the object file from the REMOTE bare repo (`objects/<aa>/<rest>`). On Windows the daemon holds a handle, so `taskkill /F /IM git-daemon.exe` first, then delete via `cmd /c del /f /q <path>` (plain `os.remove` hits WinError 5). After that, reading the blob (`git cat-file -p <tree>:<file>`) fails with the exact promisor error.

## Candidate repairs to evaluate

- `git fetch --refetch --filter=blob:none origin main` before the merge re-negotiates the entire advertised set — it survives the missing object and the merge succeeds. This is the repair that works.
- `git fetch --no-filter origin main` does NOT help when the ref was already fetched: it adds 0 objects on an up-to-date ref, so the blob stays absent. Reject it on that evidence.
- Check blob presence honestly with `git cat-file --batch-check --batch-all-objects` (contains the sha) — NOT `git cat-file -e <rev>:<file>`, which itself triggers a lazy fetch and makes the "before" look present.

## Pitfall

Saying a fix works because a merge returned rc 0 in a repo where the blob was never missing proves nothing. The failing request must first be reproduced deterministically (blob absent locally, then deleted remotely), then the candidate fix run against that same state, then presence re-checked by object list.
