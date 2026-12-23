# Anchor canon: code is the authority, prose is checked against it

## Where the canon lives

`tools/ci_anchor_gate.py` holds `CANONICAL` (four stamps) and `AUTHORITY_CHANGED` (the date the
canon last moved: 2026-12-06 BOND 8.7→-0.1, 2026-12-08 PC-09 11.9→10.7).

- Ask it, don't re-derive it: `python tools/ci_anchor_gate.py --print-canon` returns JSON with
  `authority`, `authority_changed`, and the four stamps. Never "verify" anchors by calling
  `benchmark_vs_spy` on a host without the class panels — the SPY fallback turns a BEATS into a
  LAGS and reads as drift when the hub is correct.
- `python tools/ci_anchor_gate.py` prints a banner with the date on every run, so a prompt or note
  quoting another value is visibly stale. There is deliberately no "accept both values" mode.

## Prose drifts silently: check it

After the two moves, 27 markdown lines still asserted `PC-09 11.9 LAGS`, zero said `10.7`, and
`progress_strategy_review.md` presented the retired PC-09/BOND pair as "canonical". A reader who
believes that either reports a correct hub as wrong or restores the old value, turning the gate red
for the wrong reason.

- `python tools/anchor_prose_check.py` (also `tests/test_anchor_canon_prose.py`) fails when a
  markdown anchor assertion outside `docs/strategy_hub/updates/` disagrees with `CANONICAL`.
  Trade-count table cells (`| PENNY | PC-09 | 154 / 11.27 |`) are not assertions and are ignored.
- Inside `docs/strategy_hub/updates/` old values are allowed **only** while the file carries the
  superseded notice (`SPY-fallback era` + `only authority` in the first 25 lines). Never delete
  those entries: they are the audit trail of what each regen actually verified.
- `progress_strategy_review.md` opens with a Current-canon block naming the authority file; keep it
  current or the prose check turns red.

## Run checks from a pinned origin/main worktree

Lane checkouts (`~/fte_repo`, `~/findtorontoevents_repo`) sit on stale branches and can carry an
OLD copy of the gate — checking origin/main's hub with a stale gate reports the correct hub as red.

    WT=~/AppData/Local/hermes/cache/scratch/fte_anchor_main
    git -C "$WT" fetch origin && git -C "$WT" reset --hard origin/main
    python "$WT/tools/ci_anchor_gate.py" --print-canon
    python "$WT/tools/ci_anchor_gate.py" "$WT/docs/strategy_hub/strategies_hub.json" --check-ann-method

## Moving the canon (a deliberate ratchet, never a tolerance tweak)

1. **Decide canon-vs-regen with a recompute, not by which number looks newer.** Take the hub row's
   benchmark window and recompute SPY buy-and-hold (or the row's class panel) from the committed
   panel over that exact window. If the row's window advanced past the old window end, the stored
   value legitimately moved and the hub row is the regenerated truth; if the recompute at the OLD
   window end already disagrees with the stored value, the hub is stale and the canon is right.
   Quote both recomputes (old window end vs new window end vs current panel) in the commit.
2. **Change it in FTE explicitly, all five places in one commit**: `CANONICAL` in
   `tools/ci_anchor_gate.py`, `AUTHORITY_CHANGED` (today's date), `tools/anchor_canon.pin.json`,
   the prose block in `progress_strategy_review.md`, and any test expectation that pins the value.
   Run `tests/test_anchor_canon_prose.py` + `tests/test_anchor_canon_is_pinned.py`, and run
   `tools/anchor_prose_check.py` against a scratch canon first - it names every markdown file on
   main that asserts the old value, so the prose sweep is done in one pass instead of one CI red
   per file.
3. **Then re-vendor the review repo**: copy the gate byte-for-byte and re-pin
   `tools/shared_modules_authority.json` (sha256, anchor values, `pinned_commit`). A review copy
   that disagrees with FTE fails `test_shared_module_authority`.
4. **Never widen `TOLERANCE` to make a mismatch pass** - that hides exactly the drift the anchor
   exists to catch. Never accept both values; the gate deliberately has no such mode.
5. **The mirror's hub snapshot and class panel lag behind.** The anchor test in the review repo's
   hardening gates stays red until the mirror is refreshed (the snapshot is older than the canon
   and its panel ends before the new row window). Do not hand-sync the snapshot, page or a
   benchmark value: the class-panel recompute gate will refuse values it cannot reproduce, and
   the drilldown check needs page and hub to move together. Leave the canon pin in place, revert
   any partial sync, and document the lag as the owner item (see the `review-mirror-refresh`
   skill).

## Cron prompts

A prompt that hardcodes stamps goes stale on every move. Have it call `--print-canon`, quote
`authority_changed` in its note (`canon@2026-12-08`), and treat a differing value in any page or
note as STALE PROMPT rather than anchor drift.
