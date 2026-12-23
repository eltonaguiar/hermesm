# Strategy Hub page & tracker operations

Operational side of the deployed hub (the audit-side rules live in the parent SKILL.md).
Applies to `tools/strategy_hub.py` (renderer) and `tools/forward_tracker.py` (daily replay)
on the gx10 host via `ssh eltonsgx10`.

## Render / verify cycle
- The page is generated ONLY from `docs/strategy_hub/submissions/*.json`. Never hand-edit
  `strategies_hub.json` — it is overwritten on regen. Change submission files, then run
  `python3 tools/strategy_hub.py` on the host, then verify by HTTP read-back on the host's
  service port (`http://localhost:8099/strategies.html`).
- After any code change, re-run the generator AND confirm the served HTML contains the new
  distinctive string over HTTP — a stale server process can keep serving an old render.
  Check HTTP, not just the on-disk file. The page is large (~1.6MB); sanity-check the size
  every render (a big jump flags unintended content).

## Adding a tab or panel — five coordinated edits
All five must move together inside `tools/strategy_hub.py`:
1. `<button data-t="<name>">` in the nav.
2. container div `<div class="tp" id="tp-<name>" hidden>` containing a `__TOKEN__` placeholder.
3. the JS tab-map object literal (`var map={...}`) — add `<name>:['tp-<name>']`.
4. the Python function that returns the panel HTML.
5. the `.replace("__TOKEN__", fn())` chain in the render step.
Miss any one and the tab silently fails to appear or toggle. The JS map is an explicit object
literal — a new tab MUST be listed there.

## Pitfalls
- Python %-formatting + HTML = crash on literal percent signs. A header like `<th>net %</th>`
  inside a `%`-formatted string raises "unsupported format character" — only once the branch
  actually renders. Use `&percnt;` for a literal `%` in %-formatted HTML.
- Field-name drift between producer and consumer. forward_state.json open positions expose
  `last_close` (and `unrealized_pct_net`, `age_days`, `exit_due_days`), NOT `last`; a panel
  reading `p.get("last")` shows "no mark yet" even when a close exists. Read with a fallback:
  `last if last is not None else last_close`.
- New strategy → tracker integration requires three edits: the KEYS list, the meta_syms
  mapping (symbol(s) it trades), AND a seeded empty state entry in forward_state.json
  (`open_positions: []`, `closed_forward_trades: []`). Missing state makes the full run fail
  silently. Then run the tracker once and assert replay counts == shipped ledger counts
  (anomalies: 0) before committing.
- Verify with numbers, not vibes: after the tracker run, per-strategy n/mean must match the
  shipped ledger (t_cl within rounding). Commit only after that matches.

## Syncing the served generator back to the repo
- The live server renders from the served checkout/generator, which can be NEWER than the committed repo copy (committed HTML/JSON lag live builds). Before patching, compare file sizes/mtimes of the served generator vs the repo copy and treat the served one as source of truth.
- When syncing served → repo, commit ONLY the generator source file (`tools/strategy_hub.py`), never the rebuilt data artifacts (`strategies_hub.json`, `strategies.html`): the submissions dir on disk is typically older than the live page, so re-deploying disk-built data would overwrite newer live state with stale data.
- Verify a remediation commit actually landed before reporting it: `git log -1 --format='%H %s' -- tools/strategy_hub.py` to confirm the commit touches the generator, `git branch -r --contains <sha>` to confirm it is on origin/main, and re-check the working tree is clean for that file. Then grep the committed file for the promised gate logic — a gate name (e.g. `NOT-TRACKABLE`) may not appear verbatim; confirm the behavior (e.g. `class_performance()` excluding no-ledger rows) instead.

## Durable UX fixes — patch generator, regenerate, verify deployed

The following UX fixes were added to `tools/strategy_hub.py` and persist across regenerations:

### Color-coded unrealized net (green/red)
Wrap the unrealized-net cell in `<span class='num pos'>` (≥0) / `<span class='num neg'>` (<0); else `<span class='ext'>pending first mark</span>`. CSS additions:
```css
.num.pos{color:#3fb950;font-weight:600}
.num.neg{color:#f85149;font-weight:600}
.ext{color:#db6d28;font-style:italic;font-size:.74rem}
```

### Data freshness pill
Add pill to Live Signals panel with text:
`Data as of YYYY-MM-DD — markets closed Dec 5-6; next update Dec 8 open`

### As-of tooltip on column header
```html
<abbr class='j' title='The date of the latest market close used to mark these paper positions. Markets are closed on weekends (e.g. Dec 5-6, 2026), so marks do not advance until the next trading day.'>as of</abbr>
```

### Empty state guard
Initialize `last_d = ""` before `for key in sorted(book)` loop to avoid NameError when no positions.

### Sticky header
Already present: `th{position:sticky;top:0}` in CSS.

### Verification checklist (7 checks)
After regeneration, verify the deployed HTML contains:
1. `num neg` class present
2. `num pos` class present  
3. `.num.pos{color:#3fb950` in CSS
4. `.ext{color:#db6d28;font-style:italic` in CSS
5. Freshness pill text "markets closed Dec 5-6"
6. As-of tooltip `as of</abbr>`
7. `Capital simulation unavailable` error absent

### Workflow
1. Patch `tools/strategy_hub.py` with the changes above
2. Run `python tools/strategy_hub.py` (regenerates ~284 strategies from 48 agents)
3. Verify deployed HTML size (~2.8MB) and all 7 checks pass
4. Sync ONLY `tools/strategy_hub.py` to repo (never the generated HTML/JSON)
5. Commit and push — GitHub Pages deploys on main

## Remote-edit workflow (Windows origin → ssh host)
- Multi-line Python patches containing quotes: do NOT inline inside a nested ssh heredoc — a
  single-quoted outer wrapper breaks on interior single quotes. Write the patch locally with
  `write_file`, scp it, run it, delete it.
- Shell words are still parsed by bash on the remote: keep `git commit -m "..."` messages
  pipe-free (`|` becomes a pipe). No `|` in commit-message text.
