# Auditing an answer that arrives with citations

A bibliography is the strongest-looking and least-checked part of an AI answer. An answer with 38
DOI-bearing references reads as more trustworthy than one with none, while frequently being *less*
reliable, because the reader spot-checks one real reference and assumes the rest hold.

Run these checks before quoting any figure that carries a citation.

## 1. The inversion test — do the most-cited sources argue the opposite?

Count how often each reference is used. The most-used source is where an inverted citation does the
most damage. Read the abstract of the top-cited paper and ask whether it supports the claim's
**direction**, not just its topic.

Measured case: a paper cited seven times as affirmative evidence that a strategy works had, as its
actual thesis, that such strategies die out of sample (in-sample Sharpe 2.94 -> 0.26). The answer had
the citation exactly backwards. Full-text word counts confirmed it: zero occurrences of `skew`,
`capacity`, `billion`, `counterparty`, `sudden stop`, `crisis`, `trend`, or `futures`.

**Cheap test:** `grep -oi` the claim's distinctive terms against the retrieved full text. A paper
that never uses the noun cannot support the claim.

## 2. Placeholder tokens shipped as text

Search the answer for bracket tokens that are not numbers: `[PEAD source]`, `[On-chain source]`,
`[Reality Check source]`. These are unresolved template slots the generator failed to fill. They are
the clearest possible proof that citations were never attached.

When you find one, supply the real canonical source rather than leaving it dead - e.g. White's
Reality Check is **Halbert White (2000), "A Reality Check for Data Snooping", Econometrica 68(5),
1097-1126**, and note whether it appears in the bibliography at all. Frequently it does not, while
being cited twice by placeholder.

## 3. Bibliographic metadata forensics

These patterns indicate the bibliography was assembled by title-matching, not by reading:

- **Duplicated authors** - `P. Barroso, P. Santa-Clara, P. Santa-Clara, and P. Santa-Clara`; the same
  name two or three times. Usually an extraction artifact, but it proves nobody proofread.
- **Missing author** - an entry with a title, a DOI and no author.
- **Tracking parameters inside the DOI** - `10.1108/mf-11-2013-0322?utm_campaign=repec&wt.mc_id=repec`.
  A DOI never carries query strings; this was scraped from a link.
- **Venue mismatch** - a preprint described as a journal article. Check whether the DOI is arXiv or
  Zenodo (preprint) versus a publisher. Two entries labelled "Journal Article" resolved to unreviewed
  arXiv preprints, one of which was a **commercial product paper** for the scoring system it described.
- **Missing venue/year/volume** on otherwise complete entries.

A product paper reporting its own null result is worth reading but is not peer-reviewed evidence -
say so.

## 4. Anachronism and category errors

- **Anachronism:** a 1993 paper (sample ending ~1991) cited as evidence for a 2010s episode. Check
  every date the claim names against the cited sample period.
- **Category error:** the canonical *cross-sectional* momentum paper (Jegadeesh & Titman 1993) cited
  to define *time-series* momentum, in a sentence that explicitly contrasts the two. The correct
  reference (Moskowitz/Ooi/Pedersen 2012) was absent from the bibliography - but present in another
  cited paper's own bibliography. **The right source is often one hop away.**
- **Conflated vocabularies:** commodity backwardation/contango language applied to the interest-rate
  term structure, where an upward-sloping curve is "contango" in price terms yet pays *positive*
  carry - so the claim inverts the sign as well as the vocabulary.

## 5. Keyword adjacency: the dominant failure

The most common defect is not a fake citation but a **real paper attached to an unrelated claim**
because the titles share nouns. The tell is that the paper's subject is a *different asset class or
mechanism* entirely:

| cited paper | actually about | cited for |
|---|---|---|
| Activism and empire building | activists curbing M&A | index-rebalancing flows |
| Volatility Buffering / Impermanent Loss | Uniswap V2 impermanent loss | crypto implied-vs-realised variance |
| Perpetual Futures in DeFi | perp trading volume | ETF iNAV premiums and leveraged-ETF decay |
| Global Style Portfolios Based on Country Indices | country-index style premia | crypto exchange counterparty risk |
| Optimal trend following with transaction costs | trend rules under costs | commodity backwardation / roll yield |
| The Factor Edge: Optimized Private Debt | private debt | CDS-cash basis |

**Rule:** name the cited paper's actual subject in one clause. If that clause and the claim do not
share a mechanism, it is a mismatch regardless of how real the DOI is.

## 6. What a good answer looks like

Score per reference and report the ratio, not a vibe: SUPPORTS / PLAUSIBLE / MISMATCH / PLACEHOLDER.
A measured spread of ~46% load-bearing is typical of a well-formatted but unread bibliography; a
methods spine using classics (Fama-French, Jegadeesh-Titman, White) plus correctly-matched modern
sources can be genuinely load-bearing while the market-structure periphery is decorative. Say which
half is which - a split verdict is more useful than a blanket rejection.

**Credit what holds.** "No fabricated titles" is a real finding worth stating: 22 of 23 resolving to
real papers is materially better than invention, and the correct conclusion plus bad sourcing is a
different problem from a wrong conclusion.

## 7. Duplicate pastes and false corroboration

- **Identical text pasted more than once is ONE source.** Compare character counts and diff the
  bodies; three identical pastes of the same 1,544-token answer is one model, not three.
- **N models converging is not N findings when they share a literature.** Ten of twenty answers
  ranking the same strategy first is one prior repeated. The independent signal is in the answers that
  *disagreed*.
- **A retrieval-backed answer beats a recall-backed one** - but only if you verify the retrieval. A
  tool that runs 770-paper searches and surfaces four results is still four results; check those four
  rather than crediting the search volume.
- **Watch for contradictions between answers on the same number.** Two sources can differ by an order
  of magnitude on the same metric in the same year (e.g. a funding-rate yield quoted as 55% gross by
  one and 3-5% by another). Neither may be checkable against your own data - in which case the correct
  action is to size nothing on it and say so.
