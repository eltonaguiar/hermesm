# Input-hash reconciliation (stale recorded hashes after rebuilds)

Class of failure: an artifact records the sha256 of files it was built from (inputs blocks, declared hashes). When an upstream file is regenerated, every dependent artifact keeps the old digest, and a guard comparing declared digests fails — correctly, but for a reason that is nobody's defect: the dependents were simply not rebuilt yet. The estate goes red between the first rebuild and the last.

## The reconciler pattern

Build a tool that, for every json_equal/hash_of-style guard declaring a `hash_of` artifact:

- recomputes the live sha256 of that artifact,
- rewrites EVERY recorded copy of it (each declared `copies` path) to the live value,
- iterates to a fixed point so a rewritten file's own hash propagates to the artifacts that record it.

**Critical implementation detail: propagate in-memory, not by writing at the end.** If you accumulate changes and write once after the loop, a second `--check` run still finds more stale records — the first pass's rewrites never became visible to the propagation logic. Keep a per-rel in-memory doc cache across iterations so a rewritten dependency's new hash is seen by later iterations in the same run; then the second run is a true no-op.

## Acceptance to prove

- After the fix, a second `--check` reports zero stale recordings (idempotent).
- A guard never fails merely because a dependent artifact was rebuilt first.
- An input that cannot be recomputed (artifact file missing) is left untouched and REPORTED — never invent a hash; require an explicit `stale-input` annotation with a reason instead.
- Only the fields the guard names are rewritten — nothing else.

## Verification against the estate

Run the duplicate-guard suite before/after and quote both counts (measured: 23/34 → 29/34 hold after reconciling 27 stale recordings). The remaining failures are often a different class — genuine content mismatches (e.g. ledger row-count disagreements), which hash reconciliation correctly does NOT touch; say so in the artifact so a reader does not expect them to clear.

## Concurrency note

A live worker may replace the tool file mid-session with its own implementation (different CLI flags). Verify the file on disk before relying on your version; if it changed, post the measured result and let the worker's file stand — the tree state is what matters.
