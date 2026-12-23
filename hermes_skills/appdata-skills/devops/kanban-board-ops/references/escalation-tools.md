# Turning unowned failures into cards (escalation tools)

Class of task: a guard/check is red and has no recorded owner — the failure is real but nobody is assigned, so the red row decays into background noise. The fix is a small tool that turns each unowned failure into a kanban card. Proven shape (built for duplicate guards in the antigravity review repo):

## The tool's contract

- **Input**: run the check, parse its FAIL rows. Extract per-failure: id, kind, fact, the files involved, and the disagreeing values. Handling multiple failure formats is normal — a `json_equal`/`hash_of` guard and a `provenance` guard print different detail lines; write a parser per format (regex for `path#/key = HASH` vs `<script>.py: snapshot HASH but the canonical record has HASH`).
- **Card**: for each failure with no recorded owner, create a card naming both files and both values, assigned to the last recorded writer when evidence exists (leases or provenance owner fields), else the default assignee. Never leave the card anonymous-ish — that is the whole point.
- **Dedup**: a state file keyed by the failure id (not by title) guarantees one card per pair. Re-running opens 0 duplicates. Do not rely on the card title or `--idempotency-key` alone — the state file is the authoritative dedup.
- **Auto-close**: when a failure disappears on a later run, complete its card automatically. Tolerate a card already claimed by a live worker: treat that as in-hand and skip (do not fail, do not force). Also treat an already-done/terminal card as closed and drop the state entry, so a repeated close never loops.
- **Wiring**: run it as a row in the daily suite after the check it consumes, always returning 0 (it is an escalation mechanism, not a gate — it must never make the suite red).

## Pitfalls that cost real fixes

- **`--dry-run` must be read-only, and the guard must sit at EVERY mutation.** A dry-run that still performs the auto-close pass completes live cards while claiming to only observe — it is a test mode that mutates what it inspects. Guard the close path with the same `--dry-run` check as creation, and in dry-run print what would close instead of closing.
- **Card bodies must not be double-escaped.** Building the body with `f"...\\n"` in source renders literal `\n` text on the board (one long run-on paragraph). Single-escape so real newlines render, and add a regression test asserting no literal backslash-n appears in a created body.
- **Idempotency of re-runs is a stated acceptance, make it a test.** Plant the fixture (guard fails → card created) then run twice and assert the second run opens 0.
- **Test the close path with a resolved guard.** Make a guard pass, run the tool, assert its card completes; the only legitimate refusal is a live-worker claim (assert that is skipped, not failed).
- **A generated state entry can be stale (empty files/values) from an earlier build.** Decide whether a refresh pass should rewrite stored files/values when they differ; if the guard kept failing, the entry never refreshed — that is expected, record the decision.

## Escape hatches

- A guard whose failure class cannot be parsed should still be carded with what is known (id + kind + fact), never silently dropped — an unowned red row is worse without a card than with a bare one.
- Keep the tool's stdin/stdout simple and greppable: one summary line (`N failing | opened M | already carded K | closed J`) plus one line per created/closed card, so the daily row is readable.
