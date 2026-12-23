# Claim integrity: making a published number survive contact with its own data

Use when a repo publishes strategy numbers (a page, a hub JSON, a status line) and you must be able to say whether
they are true *today*, over the window they claim, from the inputs they actually read.

Every failure below was observed in one repo in a single day. They share one shape: **a claim that nothing checks
against its object**.

## 1. Establish the data window before believing any result

The cheapest test that invalidates the most work. A panel starting 2005-01-03 turned a 22-year claim into a 13-year
one without anyone lying: the rule scored -21.7% max drawdown on the short window and **-52.1% on full history**, so
it failed its own 35% veto once the window was honest. Check the first date of every input series, and state window +
data path beside the number.

```python
# per input: first/last row, not the panel's advertised range
rows = list(csv.DictReader(open(path, newline="")))
print(rows[0]["Date"], "..", rows[-1]["Date"], len(rows))
```

Gotchas that make this step lie to you:
- Several symbols pinned to the same start date (identical row counts) is the tell of an export window, not history.
- A **panel that ends early** hides crashes; a panel that starts late hides the crash you most need (2000-2002 for a
  drawdown claim).
- Data coverage != first signal. A rule with a 12-month warm-up cannot signal in the first year of its data; print
  both ("data from 1993-01, first signal 1994-02") or a reader will assume the rule traded the whole span.

## 2. One machine-readable source of record, generated, never hand-assembled

A hand-assembled `VERDICT.json` was stale **35 minutes** after being written, because a re-run landed that withdrew
three of its six "robust" rows. A hand-written page block still said "covers 2005-2026 only" and quoted the old
figure after the pin moved to 1993+.

- Derive every published sentence and badge from one file (verdict/state JSON), at render time, from the tools'
  own output. Prose that restates a number is a second copy that will drift.
- Generate that file from its sources (`tools/build_verdict.py` reading the prereg, bootstrap results, window
  manifest, cost figures), stamp each source's sha256 into it, and refuse to write when a source is missing.
- **Never patch a generated file.** An additive field added by hand disappears at the next generation. Change the
  generator; if the generator belongs to another agent, that is the file to patch.

## 3. Validate the candidate, then publish atomically

Order matters in both directions:

- A validator run **before** the artifact is rendered compares a fresh verdict against a stale page: it fails on
  every legitimate run (a check that can only ever fail).
- A validator run **after** the page is written cannot unpublish it.

So: render to a temp path, validate the temp path against the source of record, then `os.replace(tmp, published)`;
on failure delete the candidate and exit non-zero, leaving the published artifact untouched. Prove it by breaking the
source, re-running, and hashing the published file before and after (must be identical).

## 4. The deployed copy is a different artifact from the repo file

Cron/agent jobs execute copies from `%LOCALAPPDATA%/hermes/scripts` (or the platform equivalent). Every guard over the
repo file proves nothing about what runs. Observed twice: a monthly job running a 4.6 KB copy against a 10.4 KB
source, and a 10.4 KB copy against a 12.3 KB source after a night of edits — the publish gate and the cost line
existed nowhere.

- **Self-check at startup, before any work:** if the executing file lives in the scripts folder and its sha256 !=
  the repo source, print both hashes and sizes and exit non-zero. An audit that runs daily catches staleness a day
  late; a 70-second run of the wrong code publishes a wrong page.
- Escape hatch for tests only (`HERMES_ALLOW_STALE_DEPLOY=1`), and record that limitation: a different HERMES_HOME
  changes the scripts path, and the check silently no-ops.
- Audit all script-mode jobs, not just yours: classify `match / shim / stale / orphan / missing`, where **shim** is a
  small delegating entry point (not stale) and **orphan** means no source found — freshness unprovable, which is a
  weaker state than verified and must be labelled as such. Mark the claim-bearing ones CRITICAL so a mismatch fails
  the daily health check instead of printing a line.

## 5. Normalise names before calling anything missing

Three false alarms in one night, all name variants:

| Symptom | Cause | Fix |
|---|---|---|
| panel coverage 0/17 | files are `AAPL_1d.csv`, strategies say `AAPL` | strip `_1d`, `=X`, `-USD`, `=F`; split `A+B` pairs |
| citation "missing" | artifacts cited as `MOM12` vs canonical `HEN-TAC-EQ-MOM12` | machine-readable sections carry canonical ids |
| backup restore wrote nothing | manifest keys used `\`, lookup used `_` | normalise separators once, on both sides |
| "stale" script that matches | CRLF vs LF | hash after `\r\n -> \n` |
| stale claim in prose | `-12.6%` matched a search for `12.6%` | read 200 chars of context before accusing |

Rule: a name mismatch is a hypothesis, not a finding. Normalise, re-run, and only then report. Reporting a name
variant as missing data is the same error as the missing data.

## 6. Statistical claims need their own discipline

- **Bootstrap p-values compare to the null, not to the observed statistic.** `P(|t*| >= |t_obs|)` over a bootstrap
  distribution centred on `t_obs` returns ~0.5 for everything; the null comparison is the fraction of resamples at or
  below zero (or the CI of the mean excluding zero).
- **Draws must resolve the alpha.** With Bonferroni `alpha = 0.05/N`, 2,000 draws cannot certify it (min p = 5e-4).
  Use `1/B < alpha` (20,000 draws for alpha ~2e-4) or the "p=0" is a resolution artefact.
- **A resampling correction that raises t is suspicious.** Non-overlap resampling normally lowers significance by
  discarding data; a rise (2.77 -> 3.80) means the retained subset is unrepresentative. Report both plain and
  corrected t; treat the row as provisional until a bootstrap agrees.
- **Point-in-time re-runs are the control that kills survivors.** Ledger t-stats collapsed from 4.96/4.07 to
  -0.71/1.12 on two independent panels. A backtest that survives every in-sample screen can still be an artefact of
  the universe snapshot; run the re-run before calling anything "robust".

## 7. A card body is a claim, not evidence

Task cards and handoffs cite file paths, byte sizes and hashes. One card described a scaffold and a validator that
were never written, with a conclusion ("robust_six unrecoverable") that was false because the file existed under a
different directory. Verify before building on a card:

```
for each path a card cites: exists? size matches? sha matches?
classify: held / changed_since (drift, not dishonesty) / other_repo / missing (only then, a broken claim)
```

- `changed_since` is normal: a cited size is a snapshot taken when the card was written.
- A post-hoc verifier cannot see original absence — if someone later writes the file, the claim verifies. Say so;
  do not present the tool as proof the claim was always true.
- Recoverable citations usually live in agent workspaces/attachments; search those before declaring a source
  unfindable, and post the finding on the card rather than leaving a citation a reader cannot open.

## 8. Consolidating with other agents on one checksum table

Two agents editing files that share one anchor/checksum record will each leave it inconsistent. Re-anchor **once after
the pair of edits**, record both in `re_anchor_reason`, then verify. Editing a file another agent is editing needs a
compile-and-run after every step, not one at the end: two insertions landed in a refactored function and crashed the
render twice.
