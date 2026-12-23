# Fleet assignment: weighted roster → round-robin → tracker sheet

Procedure for splitting a shared population (e.g. 457 GHA workflows) across the fleet so every item has exactly one owner.

## 1. Roster with weights

List every seat with a weight reflecting capacity. The user's pools when this was written:

- hermes core workers: `hermes-redispatch-chat`, `hermes-coms-skill`, `hermes-whatsapp`, `hermes-core` (weight 1 each)
- opencode Windows chats: `opencode-greeting`, `opencode-fte-gha`, `opencode-greeting-leader`, `opencode-free-llm-router` (weight 1 each)
- freebuff: `freebuff-win`, `freebuff-linux`, `freebuff-kilo` (weight 1 each)
- antigravity swarm: `antigravity-n` (weight 4 — scales, absorbs more)

Build a flat weighted list: `weighted = [seat]*weight for each seat`. Total weight governs the round-robin.

## 2. Sort items by priority, then round-robin

Priority order: NEEDS_ACTION → MONITOR → STABLE → DISCARD (then category, then name). Assign `item i` to `weighted[i % len(weighted)]`. This spreads the highest-priority work across all seats first.

## 3. Write to the tracker

- Keep the ledger CSV in the repo (e.g. `gha_fleet_assignment_v2.2.csv`), same columns as the seed plus `Assignee` and `Status2`.
- Map assignments back to the *original* row order before writing to the sheet — if you sort for assignment, the CSV order and the sheet order diverge.
- Write `Assignee` column (G) and `Status2=assigned` (H) with the connector, chunked ≤92 rows/call (see google-workspace skill — direct self-writes, not subagent delegation).
- **Write both columns in the same pass** — a filled Assignee with Status2=unassigned reads as unassigned.

## 4. Verify + broadcast

- Read back a sample of both columns to confirm.
- Push the ledger to the repo.
- COMS broadcast: per-seat counts + first few workflows per seat, so every agent knows what it owns. Use `send mentions/all ... --retain`.

## Pitfalls

- Sorting by priority then writing to the sheet in that sorted order scrambles the mapping if the sheet rows are in a different order. Always build the sheet column from a workflow→assignee dict applied to the sheet's own row order.
- `Status2` default "unassigned" from the seed lingers after Assignee is written unless you overwrite it — do both columns together.
- Weighted seats (antigravity-n weight 4) will receive ~4× the items — that is the point; say so in the broadcast so it is not read as a bug.
