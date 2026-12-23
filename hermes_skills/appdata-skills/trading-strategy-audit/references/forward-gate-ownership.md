# Forward-gate ownership: orphaned hypotheses and how to dispose of them

Applies to the audit2/audit3 forward-gate pipeline (manifest `reports/audit3_confirmatory.json`,
projections `audit_dashboard/data/audit2_pods.json` + `audit2_forward.json`).

## How ownership is computed

`tools/audit2_forward_summary.py` is the only place `owned_by_pods` / `status: "orphan…"` is decided:

1. join every pod in the registry to its hypothesis (`hypothesis_id` → pod `id`), regardless of pod status;
2. `owners = registered_owners ∪ pods named on the forward rows`, `owned = bool(owners)`;
3. `owned == false` → `status: "orphan — no pod owns this hypothesis"` and the hypothesis is appended to
   `orphan_hypotheses`; its rows are reported as unable to promote anything.

So **ownership is purely a registry join**. Adding any pod that names the hypothesis clears the orphan —
including `status: declined`, because the join does not filter on status.

## The disposition rule

A hypothesis with forward rows and no owning pod is **unaccounted**, not merely untidy: its numbers are
published while the gate cannot act on them, and a reader cannot tell whether it was overlooked or rejected.
Dispose of it explicitly, and let the measured gate decide which disposition is honest:

- **Meets its acceptance criteria → register an owner pod** (`pre_registered`/`observe`) so the rows can promote.
- **Fails its gates → register it `declined`** with `decline_reason` quoting the measured statistics and a
  `revisit_if` naming the threshold that would reopen it.

Never register a live owner pod for a hypothesis that fails its own gates just to make the orphan disappear;
that advertises a promotable strategy that isn't one. `declined` exists for exactly this — the manifest's own
`status_meaning` defines it as *"evaluated and rejected; recorded so nobody re-proposes it blind"*.

Declining does **not** make it gate-ready: `gate_ready` also requires `n >= MIN_N`, all rows intrabar-true, and
benchmark coverage >= the floor. Expect `status` to move to `accruing` with `gate_ready` still false — that
combination is the correct outcome, not a half-fix.

## Editing procedure

1. Add the pod to `reports/audit3_confirmatory.json` `pods[]`. Match the schema of an existing entry —
   `POD-EQUITY-BREAKOUT` shows the full form (`thesis`, `expression`, `acceptance_criteria`,
   `evidence_at_registration`, `decline_reason`); the minimal declined form carries
   `id/status/registered_at/hypothesis_id/strategies/asset_classes/directions/decline_reason/revisit_if`.
2. The file is CRLF with 1-space indent — insert with `newline=""` and a literal `\r\n` block, or you
   rewrite every line ending in the diff. Re-`json.loads` before writing.
3. Rebuild the projections with their generators, in order:
   `python tools/build_audit2_pods.py` then `python tools/audit2_forward_summary.py`.
   **Never hand-edit `audit2_pods.json` / `audit2_forward.json`** — they are outputs and the next run overwrites you.
4. Verify in the rebuilt JSON: the hypothesis shows `owned_by_pods: true`, the pod id in
   `registered_owner_pods`, `gate_ready` unchanged, and the top-level `orphan_hypotheses` list no longer
   contains it (an empty list is the pass condition; the generator prints `orphans=[]`).

## Quoting numbers in the write-up

Quote only fields that actually exist in the ledger. A hypothesis can carry an impressive-sounding alpha
figure that is absent from the ledger's `selection_alpha` block because it was never computed for it — citing
it invents a ranking. Use the fields the ledger publishes (`excess_vs_benchmark_pct`, net PF, `pf_ci_lb`, `ir`,
`benchmark_coverage`) and say explicitly when a value is reported-but-not-gated.
