# Mutual-fund evaluation intel (cross-checked 2026-12-06)

Source surfaces: antigravity_review_Nov192026 dossiers (`26_ASSET_CLASS_DOSSIERS/08_MUTUAL_FUND.md`,
`34_FINAL_PICKS_.../KILOCODE_VSCODE/INVESTMENT_HUB_ASSESSMENT.md`), the community repo fund docs, and the live hub
(`findtorontoevents.ca/findmutualfunds/portfolio1/`). Use these to set the MF evaluation tab's gates/thresholds — they
are cross-checked facts, not suggestions.

## Audit surfaces treat MUTUAL_FUND as a placeholder

- `/audit`: n=0, PF 0.0, gate_state MONITORING, sizing_allowed false.
- `money_ready_verdict`: INSUFFICIENT_DATA, n=0, intrabar_truth null.
- `/audit3`: no MUTUAL_FUND class bucket at all.
- Only cost convention exists: flat 0.08% in slippage by class — never exercised.
- Gate the class: require n≥30 priced picks before any verdict word other than INSUFFICIENT_DATA; if n stays 0,
  retire the class from the headline and keep it in an appendix only. Never read the 0.0 as a performance figure.

## Walk-forward evidence: index wins after fees

2005–2024 test, 118 funds (US MFs, ETFs, Canadian ETFs, sectors), top-pick rules each year, 4,000-run bootstrap CI,
net of fees + 0.20% switch cost:

- No selection rule (12m momentum, 3y CAGR/Sharpe, least drawdown, blend, sector rotation, lowest fee, free 0%,
  obscure momentum) beat the index with significance; several were significantly worse.
- Only "hold the cheapest broad S&P 500 fund" cleared (VOO 0.03% / FXAIX 0.015% vs SPY 0.0945%) — a fee saving, not
  selection skill.
- Implication for evaluation design: every MF evaluation must include an **index-baseline hurdle** — OOS alpha after
  costs vs the category index, with a bootstrap/DSR check at the honest N — and treat "cheapest broad index" as the
  default viable answer. A strategy whose alpha does not clear the index baseline after costs is a candidate for the
  passive alternative, not a proven winner.

## Domicile / access (Canadian investor at RBC)

- US mutual funds are generally NOT buyable in CAD accounts (FNILX 0.00% fee, FCNTX 0.39–0.74%, min $2,500).
  Canadians get the exposure via US-listed ETFs (VOO/IVV/SPY in a USD sub-account) or Canadian-listed ETFs
  (VFV.TO/XEQT.TO/US.TO) or Canadian MFs. Gate: accessibility/domicile check per account type.
- Minimums/access facts: TDB902 $100 initial, no subsequent minimum; RBF460 $500/$25; RBC Direct Investing Full-Suite
  no minimum balance and $0 maintenance; RBC GoSmart offers no mutual funds. Small-account barrier gate: initial
  minimum ≤ $2,000 (or the account size in question).
- Separate the concepts: initial minimum, subsequent minimum, monthly contribution (optional unless a term requires it),
  ETF whole-unit price, account fee vs trade fee vs MER, and DRIP (recycling distributions — not extra return).
- Settlement/redemption: MF trades may incur T+1/T+2 settlement, redemption fees, and early-withdrawal penalties; include
  these in cost-drag modeling.

## Where the live tool already exists

Investment Hub menu path "Other stuff → Investment hub → Mutual Funds" serves:
`/findmutualfunds/portfolio1/` (Fund Analysis: scenario simulator, pre-built scenarios incl. Questrade $9.95 fee and
Index-Only baseline), `report.html` (daily report, top/worst picks, findings), `stats.html` (system stats, NAV
freshness, DB tables). Cross-reference these when the MF tab reports against live data.
