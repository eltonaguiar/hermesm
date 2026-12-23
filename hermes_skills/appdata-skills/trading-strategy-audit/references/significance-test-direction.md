# Significance tests that can only see good news

## The defect shape

A binomial/directional test written as "is the result better than chance" is usually implemented as:

```python
p = one_sided_p(z)
if z < 0:
    p = 1 - p              # mirrors the p-value for a losing result
significant = (z > 0 and p < 0.05)   # so a negative z can never be significant
```

Both lines are individually reasonable and together make the test **one-directional and self-flattering**. A
win rate far below the null - the strongest evidence in the whole payload - is reported as
`is_significant: false, p = 0.9995` beside `z = -11.24`, which is arithmetically impossible and reads to a human
as "no evidence either way".

## How to spot it before trusting any "not significant"

- **Recompute the p-value from the published z.** If `|z| > 3` and the reported p is above 0.01, the test is
  broken, not the data. This check costs one line and catches the whole class.
- **Look for a sign test on the significance flag.** Any `z > 0` (or `rate > null`) conjunct in the
  significance predicate means "worse than chance" is unreachable by construction.
- **Look for a p-value ladder with no rungs at the weak end.** A coarse bracket ladder that bottoms out at
  "everything below |z| 1.28 -> 0.5" reports `p = 1.0` when doubled, which is not a p-value at all.
- **Check the direction field exists.** Without an explicit `direction` (`above_chance` / `below_chance` /
  `at_or_near_chance`), a consumer cannot tell which way a "significant" verdict points, so the UI ends up
  rendering a below-chance result as a neutral "significant".

## The fix that stays honest

- Two-sided p: `p = min(1.0, 2 * one_sided_p(|z|))`, no mirroring by sign.
- `significant = p < 0.05`, plus a separate `direction` so above/below are distinguishable.
- A first-class verdict for the bad side (`significantly_below_chance`), not a generic "significant".
- Round `|z|` before comparing against thresholds. Floating point makes `0.45 - 0.5 == -0.04999999999999999`, so
  a symmetric pair (`45/100` and `55/100`) can land on different rungs and print different p-values for the same
  |z|. A right-skewed ladder is a bug signal in itself.
- Keep a one-sided value as its own field if consumers want it, but never let it gate.

## Why the deployment matters as much as the math

A p-value bug in a displayed endpoint is a *reporting* defect that changes decisions: "not significant" invites
leaving a losing system running, where "significantly below chance over n=153, 95% CI 2-9%" is an instruction.

Verify the fix on the **live** endpoint, not in a transcription: deploy (a static/PHP surface usually ships from
a push-triggered FTP workflow), then re-fetch the JSON and confirm the new keys and the corrected verdict. If the
runtime cannot be executed locally, say so and treat a language-level transcription as pre-flight only - a
passing transcription is not evidence that the deployed code changed.

## Pair the math with an operational consequence

Fix the statistic, then make the pipeline state it: an annotation emitted on every run (`::warning` with n, z, p
and the CI) turns a silent anti-predictive result into something visible in the run list. Warning rather than
exit - an anti-predictive strategy is a finding about the strategy, not a failure of the job that measured it -
and the same distinction keeps the run's own failures readable.
