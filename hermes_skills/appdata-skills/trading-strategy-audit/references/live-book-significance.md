# Is the live book's expectancy real? (significance, not description)

Per-source means, win rates and PnL sums describe a book. They do not say whether it differs from zero. This is the
step that turns an audit into a verdict.

## State the four things or the number means nothing

```
V            the value measured (e.g. percent return per closed pick)
N            row count AND how many groups it splits into
construction equal weight? compounded? costs included? one observation per trade?
test         t = mean / (sd/sqrt(n)), two-sided, against zero
```

## Multiplicity and overlap

- Testing `k` sources at alpha 0.05 needs a Bonferroni threshold of roughly `|t| > 2.58` for k=5 (not 1.96). Quote the
  threshold with the table; correction makes a *promotion* harder, which is the direction that protects the claim.
- Trades overlap in symbol and time, so effective N is below the row count and is usually unknowable from the
  payload. Report a **halved-N sensitivity** column: `t/sqrt(2)`. If the sign survives both the correction and the
  halved sample, the conclusion is robust to the objection you cannot rule out.

## What the numbers look like in practice

Worked shape (3,500 closed rows, 19 sources, 5 with n>=30): per-source t from -5.68 to +0.75; aggregate mean -0.33 pp,
t=-4.36, t/sqrt2=-3.08. Two sources significantly negative on their own; one source at 52% win rate with t=+0.75.

Reading rules that follow:

- **"No proven edge" and "a measured negative edge" are different findings.** A mean of -0.33 pp with |t| > 3 on a
  large sample is a result; reporting it as "unproven" undersells the evidence.
- **A win rate above 50% is not an edge.** Ask for t. A 52% rate on n≈100 is a coin flip that landed well.
- **Concentration decides the remedy.** If one source is half the rows and significantly negative, killing it changes
  the book; if the loss is spread evenly, the whole emitter set is the problem.
- **Costs are absent, not zero.** Check that the cost-adjusted field is actually populated before quoting gross
  numbers: a schema field present on 0 of N rows means every published figure is gross of fees, spread and slippage,
  and adding costs can only deepen a negative book — which strengthens that conclusion and weakens any positive one.

## How to phrase the answer

Give the one-line verdict with its evidence: "no, not because the sample is small — N rows at t=-4.36 is a large
sample pointing the wrong way — but because expectancy is negative before costs and the field that would apply them
is empty." Then the table, then the caveat that bounds it (overlap, multiplicity).
