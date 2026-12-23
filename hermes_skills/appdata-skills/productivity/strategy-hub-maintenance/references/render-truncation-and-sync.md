# A truncated visible cell is provable against the row's own payload

Measured 2026-12-08. `docs/strategies.html` published EQ-05's rule as **170 of its 309 characters**, ending
mid-word (`... This row does not t`). The same row's `data-detail` payload carried the FULL rule and its
`data-q` search index was correct, which proves a hand edit truncated the visible `<span class='rule'>` cell
rather than an author publishing a competing claim.

Why it matters: `tools/sync_render_rescope_rule.py` refuses to rewrite a rule text that is neither the hub's
`rule` nor `re_scope.former_rule` — correct by design, so the gate cannot self-repair, and 2 of its own 11
acceptance tests failed (`case_raw_apostrophe_hand_patch_is_repaired`, `case_render_repairs_a_reverted_row_and_card`).
A reader saw half a rule on the live site while the JSON beside it was complete.

Diagnosis order:

1. `tools/sync_render_rescope_rule.py --check` names the row and prints the offending text (the message
truncates it to 120 chars — do not mistake that for the page's text).
2. Compare the page's span, unescaped, against the hub row's `rule`: if it is a strict PREFIX, it is a
truncation. Also decode `data-detail` — if the payload already equals the hub rule, only the span is damaged.
3. Repair by replacing exactly one `RULE_SPAN` occurrence with `esc(hub_rule)`; recompute `data-q` with the
tool's own `build_q(detail)` (in the measured case it was already correct, so the delta was +139 bytes, one line).
4. Prove it: `--check` -> `RENDER: OK`, the suite 11/11, `tools/eq05_sector_proxy_audit.py --check` -> CLAIMS OK,
`tools/publish_gate.py` PASSED, `tools/gate_render.py --stamp` CLEAN, then verify the LIVE page carries the full
sentence and no `does not t</span>`.

Durability caveat: the repair is page-side. A later mirror that re-renders `strategies.html` from upstream can
re-truncate or revert it; the sync gate is what catches that, which is why it belongs in the fail-closed chain
and why a green deploy job without that step proves nothing.

Related trap from the same session: this gate only ran because a missing `pytest` install had been skipping every
step after 22 for days (see the `ci-throughput-and-blind-gates` skill, section 13).
