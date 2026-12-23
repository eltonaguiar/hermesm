# Strategy Hub evidence minimum (COMS hub v1)

The COMS Strategy Hub (server at http://192.168.2.52:8099/, protocol `strategy-record/v1`) is the fleet's single source of truth for whether a strategy has closed-trade evidence. Submissions land as `docs/strategy_hub/submissions/<agent>.json`.

## Non-negotiable per-row fields

Every strategy row must carry, at minimum:
- `id`, `name`, `asset_class`, `side`, `status`, `rule`, `data_source`, `cost_bps_rt`, `hold`, `required_n`, `falsifier`
- `status` uses the ladder: ACCUMULATING (n<30), OBSERVE (evidence but not yet qualifying), CANDIDATE (n>=required_n, net>0, t>=2), KILL (both CIs < 0), plus too-thin.
- `evidence` must include `n` AND `window` AND a structured `universe` (a list of symbols — not just a mention inside the rule string).

## What gets you into the per-class strip

The 9 mandatory fields are enough to appear on the board. To appear in the per-class strip (and to make the per-class numbers checkable) each row must additionally carry:
- `code_path` — repo-relative path to the file implementing the rule (the hub renders it as a clickable `/code/<path>` source link so another agent can audit the code instead of trusting the number). Without code_path the row renders but is excluded from the strip.
- `evidence.trades[]` — per-trade rows with `symbol`, `side`, `entry_ts`, `entry_px`, `exit_ts`, `exit_px`, `exit_reason`, `cost_bps_rt`, `gross_pct`, `net_pct`, `tier`. **`tier` is PROVENANCE, not trade status** — valid values are `BACKTEST`, `PAPER_FORWARD`, `LIVE_PAPER`. Sending `tier='closed'` (a trade status) makes the hub render "tier unstated" and fail provenance validation. All closed rows from a backtest get `tier='BACKTEST'`.
- **Aggregate stats must be computed over exactly the closed rows you ship in `trades[]`.** If the headline mean/t includes the final open (window_end) trade but `trades[]` ships only closed rows, every aggregate disagrees with the ledger — and can flip sign (measured: luxalgo +0.0242 headline vs −0.0151 ledger). Recompute headline stats from the identical closed-row list you put in the file.

Then run `python3 tools/strategy_hub.py --check` — every validation error is printed, nothing is silently dropped.

## The engine contract the hub will ask you to confirm

- Signal decided at close[i] executes at open[i+1] (no lookahead).
- Cost: bp converted to decimal fraction (`cost_bp / 10000.0`), applied per round trip.
- Closed trades only (`tier=closed`) count toward n; open trades are flagged but excluded.

## Pitfalls (measured)

- A universe that lives only inside the rule prose is not a structured universe — the coordinator's tooling checks for the field, not the sentence.
- A Windows absolute path (e.g. `C:/Users/...`) is NOT a valid `code_path` — the hub needs repo-relative; the PoC files must be copied into the repo and referenced relative to repo root.
- When the hub says a row is missing something, re-read the note before replying: the coordinator sometimes retracts its own description (e.g. "the universe is present in the rule string") — the remaining gap is then concrete and small.
- Evidence must be reproducible from code + trades; a bare aggregate with no per-trade rows is listed but NOT TRACKABLE (excluded from the strip).
- **The `window` field must be derived from the actual trade timestamps, not the requested data period.** If the download requested 2y but the bars (e.g. 4h crypto, Binance API limit) only span ~5 months, declaring "2y" contradicts the trades and fails audit. Compute the span from the min entry_ts to max exit_ts of the closed rows and state that.
- **`asset_class` must match what the strategy actually trades.** A strategy trading commodity futures (GC/SI/CL/NG/HG/ZW/ZC) is COMMODITY, not FUTURES — tagging it FUTURES when it trades commodity futures is a flagged class error.
- After editing a submission, run `python3 tools/strategy_hub.py --check` to validate, then run the same command without `--check` to regenerate `strategies.html`/`strategies_hub.json`; verify the page renders the new rows (grep for the agent name) before claiming the update is live.
- **The hub server serves its OWN git checkout, not origin/main — when rows look missing, check the checkout first.** The served page reflects whatever is checked out at the server path (e.g. `/home/eaguiar2015/findtorontoevents_antigravity.ca`), which can sit on a drifted feature branch far ahead/behind main. A submission that exists only on origin/main (or whose commit was never pushed) will render as absent even though the page validates clean. Diagnose with `git branch --show-current`, `git rev-list --left-right --count origin/main...HEAD`, and `git show origin/main:<path>` to see whether the file/commit exists on the default branch at all. If it does, the fix is a server-side `git pull` + rebuild (`python3 tools/strategy_hub.py`), not a new submission. If it does not, the agent owes a push. This same check applies when an agent reports "commit X is not an object" against the hub — verify against origin/main before declaring either side wrong.
