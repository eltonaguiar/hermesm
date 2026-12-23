# Insider event data (SEC Form 4) — the acquisition recipe and its two traps

Use when testing an insider-signal hypothesis (open-market purchases, sales, cluster buying) or any
filing-driven event study. Read alongside rule 33: measure supply first, then filter provenance, then run
returns. Free, keyless, complete, and point-in-time by construction — which is why it beats most retail
feeds for this class of test.

## Endpoints

| Purpose | URL |
|---|---|
| ticker → CIK | `https://www.sec.gov/files/company_tickers.json` |
| per-issuer filing index | `https://data.sec.gov/submissions/CIK##########.json` (10-digit zero-padded) |
| raw filing | `https://www.sec.gov/Archives/edgar/data/<cik>/<accession-nodashes>/<raw-doc>` |

Rate-limit to ~8 req/s with backoff; SEC's fair-access guidance is ~10 req/s.

## Two gotchas that each cost an hour

1. **`data.sec.gov` returns 403 with no `User-Agent`.** Send one on every request (`User-Agent:
   <app> <contact>`); a bare urllib default is refused.
2. **`primaryDocument` in the submissions JSON carries an `xslF345X06/` prefix and that path serves
   RENDERED HTML, not XML.** Take `os.path.basename(doc)` to get `form4.xml`. The tell is a 200 response
   whose body contains no `<ownershipDocument>`; a parser keyed on that root tag then silently returns
   zero rows and looks like "this issuer files no Form 4s".

## Fields to parse

Per filing: `issuerName`, and per reporting owner `rptOwnerName`, `officerTitle`, `isOfficer`,
`isDirector`. Per `nonDerivativeTransaction` block: `transactionDate`, `transactionCode`,
`transactionShares/value`, `transactionPricePerShare/value`. Derivative-table rows are a different
schema and are not the event.

**Parse owner attributes per `reportingOwner` block, not once per document.** A filing may carry several
owners — an entity and an individual officer together — so a single global `isOfficer` read either loses
the officer's purchase or credits the entity's, and both errors are invisible in the row count.

## Validate the lag before trusting anything downstream

Form 4 is legally due within **2 business days**. Compute `filing_date − transaction_date` over the
collected rows and report median and p95. Measured on 2,616 rows: median **2**, p95 **3** — correct. A
p95 in the tens of days means the pipeline is timestamping something other than the filing, and every
return in the study then contains look-ahead. **Entry is the filing date's next open, never the
transaction date** — the transaction is private information until filed.

## Codes: what is the event and what is the control

| Code | Meaning | Role |
|---|---|---|
| `P` | open-market purchase | **the event** — voluntary and costly, so information-bearing |
| `S` | open-market sale | **control, not a strategy** — liquidity, diversification, tax |
| `A`, `M`, `F`, `C`, `G` | grant, option exercise, tax withholding, conversion, gift | excluded — mechanical, no discretionary signal |

Keep `S` in the run as the asymmetry test: if `P` and `S` produce the same matched excess, the signal is
not information and the hypothesis is dead. Purchases run roughly **1 in 20** rows, so budget collection
for the asymmetry, not for `P` alone.

## Supply: the event is not where the headlines are

Mega-cap insiders do not buy in the open market — they are granted stock and they sell. Measured over 60
recent filings per issuer: **0 purchases in 290 rows across 8 mega caps**, against **46 in 2,616 rows
across 24 small/mid caps**. So the event concentrates in names where the matched control is weakest and
impact is highest: report the event set's ADV distribution, and expect small-cap concentration to be the
first alternative explanation for any positive result.

## The contamination trap: 10% owners are not insiders

The `P` stream mixes two populations, and the dollar values make the mix obvious: median purchase
**$250,386** with a 25th–75th range of **$10k–$1.27M** is a person buying stock, while a mean of
**$34.8M** and a maximum of **$999.9M** is a sovereign or strategic holder scaling a stake.

**But do not infer the owner mix from that distribution — measure it, with the right truthy test.** A
first-owner parse that filtered on the literal string `"true"` reported only **7 of 52** purchase rows as
officer-or-director, which reads as "85% of purchases are corporate block trades". Parsed per
`reportingOwner` block with `str(v).strip().lower() in ("true","1","yes","y")`, the same rows give
**48 of 52** owner-rows carrying an officer or director (**44 distinct transactions**), of which **31**
are officer-or-director *and not* a 10%-owner. So the contamination concern is real in **dollars** and was
largely imaginary in **counts** — report owner-rows and distinct transactions separately, and never trust
a count produced by `== "true"`.

Filter to `isOfficer or isDirector` **before** computing any return, and report the three counts (all
`P` owner-rows, officer/director owner-rows, officer/director-and-not-10%-owner). Unfiltered, the dollar
weight of corporate block trades means a positive result may be measuring whether a sovereign fund's
accumulation predicts returns while being written up as "insiders know something".

## Design the test around what this data can and cannot say

- Entry next open after filing; exits 21 / 63 / 126 trading days.
- Benchmark = same-date mean forward return of other symbols in the same **ADV tercile × momentum tercile**.
- Cost bracket reported at every level (floor / central / ceiling), never one number.
- Symbol-cluster bootstrap plus a within-symbol **date-shift placebo** as the falsifier.
- MDE at **80% power** (constant 2.80) beside every cell, and the required-n for the effect claimed.

## Known ways this looks like an edge without being one

- Small-cap concentration (weak control, understated impact).
- Cluster-then-announce: purchases ahead of a known catalyst are not tradable unless the catalyst is also
  unpredicted — report the share followed by an 8-K within 60 days.
- Survivorship in the ticker list: delisted issuers, where insider buying is most often wrong, are absent,
  so the bias runs **toward** a positive. State it beside any positive result.
- Filing-date staleness (see lag section) — assert the distribution rather than assuming it.
