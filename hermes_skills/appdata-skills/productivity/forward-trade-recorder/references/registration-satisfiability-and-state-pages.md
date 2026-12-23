# Registration satisfiability, and pages that cannot drift

Two jobs that go together: prove a registration's gate can close in its own horizon, then make that finding visible on every
surface a reader might open.

## 1. The rate audit

For each registration (five-survivor filings, per-strategy terms files), for every live candidate:

```
trades      = len(ledger rows for the strategy)
years       = 2026.9 - first_entry_year          # or now - registration, whichever the question needs
per_year    = trades / max(1.0, years)
months      = (required_n / per_year) * 12
months_gate = (floor / per_year) * 12 if floor else months     # the GATE is the floor where one exists
fits        = months_gate <= horizon_months                    # the registration's own deadline
```

Rules that decide the verdict:

- **Gate = floor, not target.** HRV-EQU-1 at 16.8 trades/yr: `required_n` 40 is 28.6 months (over a 24-month horizon) but the
  filed floor of 15 is 10.7 months and fits. Judging the gate by the target manufactures a failure.
- **Withdrawn candidates are history.** Print their numbers; do not fail the row on them.
- **A new impossible gate must fail the same day**: the audit belongs in the daily contract, not in a one-off artifact.

Measured output worth recognising: MOM12 100 trades at 26.5/yr = 45 months; DONCH55 100 at 10.5/yr = 114 months; EQ-09 72 at
12.0/yr = 72 months; EQ-05 100 at 11.9/yr = 100 months — all against a 24-month horizon. Four withdrawals that were correct,
judged by four gates that could never close.

## 2. Power arithmetic: choosing a floor, not guessing one

A floor is defensible when the effect already observed would still clear the bar at that n. With a holdout `mean`, `sd` and a
known `t` at `n`, recover `sd = mean * sqrt(n) / t`, then `t(m) = mean / (sd / sqrt(m))`.

Worked: mean 5.37%, t 3.19 at n=33 → sd 9.67 → n=12 gives t=1.92 (fails), n=15 gives 2.15, n=17 gives 2.29, n=20 gives 2.48.
Pick the smallest n that clears, then check it is reachable: n / (per_year/12) months. If the floor is reachable but a
falsifier's recent-window is not, size the primary test on the full record and make the window mandatory at the extension.

## 3. A generated state page

One page, every line read from a file: `**Gate: BLOCKED · 0 proven · 0 capital**`, what is claimed, what is measured forward
and what is missing, whether the gates ever had a chance, what is trusted and why, what the reader must NOT conclude, and the
decisions waiting on a human.

- **`--write` / `--check` pair**, with the `--check` wired into the daily contract. Prove staleness by editing one source,
  requiring exit 9 ("STALE - regenerate"), then restoring and requiring 0.
- **Decisions come from the board, not from prose**: `hermes kanban list --status blocked --json`, print id + the question.
  When a card's body does not restate its question, print `read the card`; when the board cannot be read, print `unknown`,
  because absence of a listed question is not the same as no question waiting.
- **Derive every number at render time**, including the check count (import the contract module and count its `CHECKS`) and
  the mutation count (read the matrix). Where a number cannot be derived, print the requirement and cadence instead of a
  figure — a typed count is a guess with a timestamp on it.
- **Parsing a tool that prints JSON *and* a human summary**: `json.loads` raises `Extra data`. Use
  `json.JSONDecoder().raw_decode(text[text.find('{'):])[0]` so the summary after the object is ignored.
- **Call the audit in-process** rather than scraping its stdout: `importlib.util.spec_from_file_location`, set `sys.argv`,
  `contextlib.redirect_stdout`, then `raw_decode`. The page then cannot claim more than the arithmetic supports.
- **A section that says what not to conclude is part of the artifact**, not padding: "machinery health is not evidence about
  a strategy", "a candidate with zero forward trades is not investable", "the withdrawn rule lost 28.4% in 2001 while SPY
  lost 11.8%". Those are the sentences that stop a future reader from quoting the top line as a result.

## 4. Wiring checklist

- [ ] audit tool prints rate, months-to-gate, fit, and uses the floor when one is declared
- [ ] withdrawn candidates reported, not failed
- [ ] audit wired as a contract row so a new impossible gate fails immediately
- [ ] page renders from sources, has `--check`, and that check is a contract row
- [ ] staleness proven both ways (source edited → 9; restored → 0)
- [ ] the finding appears in the verdict builder and the memo block, not only the page
