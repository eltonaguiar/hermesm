---
name: antigravity-evidence-pages
description: Maintain the antigravity evidence/readiness pages and gate.
version: 1.0.0
author: Hermes Agent
license: MIT
expires: never
metadata:
  hermes:
    tags: [antigravity, github-pages, evidence, gates, preregistry, trading-audit]
    category: software-development
---

# Antigravity review evidence pages

## When to Use

Use when editing or regenerating the audit pages of `eltonaguiar/antigravity_review_Nov192026`
(the hub at `/strategies_merged.html` plus `/evidence.html`, `/readiness.html`,
`/preregistry.html`, `/repair.html`, `/risk.html`).

For the statistical controls behind any claim on those pages — dedupe identical series, non-overlapping
trades, side-aware price identity, multiple testing, chronological OOS split, universe/survivorship, cost
normalisation, evidence-quality buckets and the buy-and-hold benchmark — follow
`trading-strategy-audit` → `references/control-ladder.md`. Apply the ladder BEFORE rendering a survivor
count, and render the funnel (advertised → distinct → nominally significant → after multiple testing → after
OOS → after universe) rather than a single t-statistic.

For the per-asset-class gate ladder (CANDIDATE/FORWARD/PROVEN thresholds, cost of record, and the current
paper-registration blockers — T4T fill gate + PBO UNAVAILABLE), see `references/gate-ladder-and-paper-eligibility.md`.

## Class-level analysis (across the hub's rows, not per page)

When the ask is "is any asset class actually skilled" rather than "does this page agree with its artifact",
two tools exist in this repo and the method they implement is in `research:market-edge-hypothesis-testing`
(Gate 2):

```bash
python tools/class_expectancy_audit.py --write     # docs/class_expectancy_audit.json  (n_eff, PF, Bonferroni bar)
python tools/timing_skill_null.py --write           # docs/timing_skill_null.json      (same-asset window null)
```

The null MUST be era-matched (±365 days around each trade). An all-history null made CRYPTO and EQUITY
look skilled (t 3.20 / 3.05); era-matched they fell to 1.85 / 2.15, below the 3.76 bar, and ETF came out
reliably worse than random. FUTURES/FOREX have no local bars, so report them as unmeasured, never zero.

## Layout and regeneration

Local clones (TWO exist; check `git log -1` before committing — a commit in the wrong one is
invisible to the other until someone pulls, and `git pull` there can look like a lost change):
`C:/Users/zerou/AppData/Local/hermes/cache/scratch/anti_repo` (tracked clean at origin)
`C:/Users/zerou/antigravity_review_Nov192026` (where the kanban seats commit; runs ahead of origin)

When artifacts record the sha256 of their inputs and an upstream rebuild goes stale, reconcile the
recorded hashes in dependency order (fixed point, in-memory propagation) — full recipe:
`references/input-hash-reconciliation.md`.

Every page is generated, never hand-edited:

```bash
python tools/build_evidence.py      # evidence.html + evidence_stats.json
python tools/gen_readiness.py       # readiness.html (24 gates, four sources; --check for drift)
python tools/build_readiness.py     # readiness.json only; delegates the HTML to gen_readiness.py
python tools/verify_readiness.py    # gate on the rendered page: RD-1..RD-4 + banner (exit 1 = drift)
python tools/build_overview.py      # overview.html — the KPI strip; regenerate, never hand-patch
python tools/build_risk_model.py    # risk.html + risk.json (sizing, PBO, concentration)
python tools/repair_ledger.py       # repair.html + trade_log_clean.csv
python tools/preregistry.py         # preregistry.html + preregistry.json + pins
python tools/publish_gate.py        # CI gate; --update re-records the ratchet baseline
python PLAN/tools/js_lint.py        # must pass before any commit
```

`tools/publish_gate.py` runs in `.github/workflows/pages.yml` before the build, so a
regression blocks deploy. `gates.yml` ("hardening gates") is an independent workflow and does
NOT block Pages — they fail and recover separately, and both can be green at once. Judge each by
workflow name *and* head sha (`gh run list --branch main --json workflowName,headSha,conclusion`),
never by "the latest run": a green hardening-gates run says nothing about the deploy, and a red
Pages run whose failing step is "Flat ledger parity" is not the gate you just fixed. Treating
gates.yml as "permanently red" is the opposite error — it hides the run where your own fix worked.

**After a fill re-price, the hub's descriptive blocks must be restated before Pages can pass**
(`price_coverage`, `fills_unpriced`, `headline_mismatch`, `all_trades.csv`, `trade_log.csv`, `regenerated_at`,
and the ratchet baseline). Full chain, in order, with the local prerequisites and the pitfalls:
`references/restating-claims-after-a-reprice.md`.

**Before diagnosing "hardening gates" as a CI bug, read one failing log.** It normally fails because the
repo's own data fails its own fail-closed check — currently the two P0s in `action_status.json`
(T1 registry metadata, T4 fill reconciliation). The DSR-advertising reasons that used to add ~26 more
lines are gone since the PBO/DSR gate demoted the claims, so a run BLOCKED on exactly T1+T4 is the
expected state, not a new regression. Editing the workflow is the wrong lever and hides the finding.
  Know what each P0 actually asserts before proposing a fix (`tools/verify_action_plan.py`,
  `check_T1` / `check_T4` / `check_T5`):
  - **T1 — a forward trade must CLOSE** (`closed_tests >= 1`); a fresh progress file is not enough.
    `closed_tests=0` beside `registry runnable=8/9` is the PRE-FORWARD state, so **no code change can satisfy
    it** — only a closed forward trade can. The honest handling is to annotate the check as expected-open
    with the clock-start date, never to weaken it so CI goes green.
  - **T4 — ledger price reconciliation**: `within_pct >= 80` AND `matched >= 400` AND median implied cost
    `<= 26 bps` AND a documented `fill_convention`. Measured 17.6% within / 352 matched (median cost 18.9 and
    the convention both fine) is a REAL defect, not a threshold argument, and it shares its root cause with
    the missing price panel — rebuild the panel, re-run the reconciliation, re-measure. Report it as two
    different kinds of red (fixable defect vs clock-not-started) in
    `docs/review_<date>/t1_t4_decision_brief.json`; treating them alike is why the decision stalls.
    Before proposing any fix, run `tools/ledger_reconcile.py` and read `docs/ledger_reconciliation.json`'s
    `price_reconciliation.convention_sweep`: measured, NONE of the four documented fill conventions clears the
    80% bar (best = same_bar_open 53.7%), so it is not a convention-label mismatch — the fills themselves are
    unreproducible. `fill_containment` is the tell: 98.5% of fills sit INSIDE their bar envelope, so prices
    exist on bars and the >25bps gaps are intraday-stamped executions vs the bar's open/close — rebuilding the
    panel alone will not clear it; per-engine fill-convention identification (STOP/INTRA/SMALL families) is the
    actual root cause. Never trust a named "fix" branch from an audit: `git fetch origin <branch>` then diff
    against main — the measured remote t4 fix branch was behind main and its own full-ledger re-measure was
    still 19.1% < 80%.
  - **T5 is a third P0 — the trial-registry reconciliation — and its verdict lives in `check_T5`.**
    `docs/trial_registry_summary.json` must agree with the COMMITTED snapshot `data/edge_rounds/results.jsonl`:
    `summary.trials_reported` must equal the sum of `trials_total` over the snapshot's rows, and
    `summary.family_rounds` must equal the number of distinct `(round_id, family)` pairs there. The check
    deliberately reads the committed snapshot, never the host's live rounds dir — a missing snapshot is a FAIL
    ("cannot be reconciled by any reader"), so run `tools/build_trial_registry.py --from-live` and commit the
    snapshot, don't leave it to the host.
  - **A reported red is a hypothesis until verified against origin/main — a stale local checkout or an
    intermediate regeneration state can disagree transiently.** The cron reported "T5 back red
    (81,911 reported vs 102,073 summed)"; reading origin/main's committed artifacts showed summary
    (rows=790, trials_reported=106385) and snapshot (sum=106385, 287 pairs) agree exactly, with
    `action_status.json` (02:37Z) back to 12 pass / 2 fail, T5=PASS. The numbers coalesce as the registry
    rebuild lands; confirming against the committed origin/main state (via `git show origin/main:<path>`, not
    the local working tree) is what separates a real regression from a mid-build artifact. Do the same for any
    P0 that flips between runs before opening a card on it.
A run whose only output is "Startup failure" with a request ID is a GitHub Actions platform incident —
check githubstatus.com before touching YAML.

- **`cost_bps_rt` is the cost the ledger already charged, not the audit hurdle.** The field's convention is `COST[asset_class]` in `tools/strategy_hub.py` (per-class modal value in every class; `mean(gross_pct−net_pct)×100` reproduces it exactly on rows that ship gross). `REAL_COST_BPS` / `cost_stress_parent.json` floors are applied to `gross_pct` inside `build_evidence.py`; copying them into the field makes the 2×-cost gate subtract more than was charged. A null row omits the key entirely (no `"cost_bps_rt": null`), so backfilling is an insertion below the row's `"id"` line, not a value replace, and rows for the same id also exist in `class_baseline_leaderboard` — target the object containing `"source_file"`.
- **Never `git hash-object` a working-tree file in a `core.autocrlf=true` repo.** The raw bytes are CRLF while the repo stores LF, so the commit rewrites every line (1.57M-line diff on the 48 MB hub) even though the JSON is unchanged. Convert CRLF→LF before hashing, or stage with `git add` and let the filter normalise. Check the net `git diff --numstat <pre-work>..<tip>` is insertions-only for the exact rows you touched.
- **The shared checkout can flip `docs/strategies_hub.json` to `UU` (unmerged) under you.** Other seats run pulls/merges there while you edit; a 99 MB file with `<<<<<<<` markers is the tell. Keep the validated staged copy outside the repo, push via `commit-tree`, then `git checkout origin/main -- <path>` to resolve the index and re-verify the worktree parses.
- **A typed gate verdict goes stale the next time the gate moves — stamp it into a marked element instead.** `docs/state.html`/`readiness.html`/`preregistry.html`/the forward tables have builders, but the merged hub, the paper tracker (HTML *and* its JSON note), the market-snapshot/clean-data/picks-vs-benchmark footers and the simulations header have none, and every one of them had typed "BLOCKED · 12 pass / 2 fail". When the gate went CLEAN those nine surfaces were unreachable by any regeneration, and when a peer then added a P1 check the split moved to 14 pass / 1 fail within four minutes. The durable fix is `tools/stamp_banner.py`: it rewrites the body of any element carrying `data-gate-verdict` (`STATUS (P pass / F fail)`) or `data-gate-status` (`STATUS`) from `docs/gate_stamp.json` on every Pages build, so a flip needs no hand edit; JSON notes cannot be stamped, so make them verdict-neutral ("no capital is authorised; the verdict is docs/gate_stamp.json"). Pair it with `tools/check_gate_phrases.py` (`gates.yml`), which compares every *other* gate claim a page prints — named-gate statuses and pass/fail splits — against the stamp, excludes the deploy-stamped banner/spans, and skips the three-figure `N pass / M fail / K not wired` form because that is the readiness sheet's own count. A gate whose only evidence is a green run is untested: pin both directions (7 cases), and expect it to fire on a peer's verdict flip before the pages follow — that is the gate working, and the fix is to stamp, not to re-type.
- **A step that reads `skipped` is not the fix failing — check whether the run's commit predates the fix.** A scheduled `refresh data sources` run showed `Re-mark live picks tracker` as skipped beside a red `market_survey` step, and the page blamed the fix; `git merge-base --is-ancestor <fix> <run head>` showed the run executed at a commit cut 90 minutes before the `if: always()` commit, so the workflow file it loaded never contained the fix. Before writing "the fix is unexercised because the preceding step fails", resolve the run's `headSha` against the fix commit; the honest sentence names the checkout, the fix sha and the first run that can test it.
- **A superseded pre-registration must be carried as SUPERSEDED, never dropped.** `tools/publish_gate.py` fails on a removed pin, and dropping the entry deletes the record of a filed trial, so `tools/preregistry.py` reads `docs/kyt_preregistrations.json`'s `superseded_entries` and keeps the published bytes with a `SUPERSEDED` badge and `counts_as_new_trial: false`. A universe corrected in place is `CORRECTED` only when **every** moved field is attributed: the record's from/to must reproduce the new value, and a `gate.trials`/`gate.t_min` move is accepted only if the family really lost that many tests to supersession AND both hurdles equal `z(1 − 0.025/trials)`. Anything else stays `MUTATED` with the fields named. Re-pin in the same commit — the two-file diff (registry + pins) is the review mechanism the chain cannot provide.
- **A coped page's forward table is only as fresh as the upstream checkout it came from.** `docs/strategies.html`'s two forward tables are a render of *upstream's* `prereg_forward.json`, so they kept publishing a superseded duplicate at 0/100 and a closed test at 0/100 after this repo's artifact had moved. `tools/refresh_forward_tables.py` re-renders just those tables (heading, provenance sentence, caveats, rows) from this repo's `docs/forward_progress.json` in upstream's own markup, with `--check`. It must be re-run after any upstream re-mirror; it is deliberately not a CI gate because the artifact advances hourly and a stale-but-not-wrong table should not block every seat.
- **`docs/state.json` must not carry a verdict at all.** A verdict word or a pass/fail split in the page's data file is the same defect as one typed into a builder: it survives every regeneration. Keep the measurement facts (which P0 closes, T1 `closed_tests`, T4's convention-fit numbers, the T4T executable reading) in the data and let one derived sentence in `build_state.py` print the verdict from `gate_stamp.json`/`action_status.json`.

## Pitfalls that have actually cost time here

- **`readiness.html` now has a machine checker — run it, don't eyeball the page.**
  `python tools/verify_readiness.py` parses the rendered HTML and asserts RD-1..RD-4 against
  `action_status.json` (T1), `gate_stamp.json` (blocking), `forward_progress.json` (tests/closed),
  `regime_drawdown.json` (80 of 197, worst CM-12 -182.2%) and `strategies_hub.json` (ann_method
  227 of 296), plus "verified-issues banner present iff a check fails" (banner = element
  `id="readiness-verification"`). `tools/test_verify_readiness.py` proves all nine cases in both
  directions, so a green run is trustworthy. It expects: a scorecard table with
  `#`/`Criterion`/`Status`/`Evidence (computed)` headers and one row per gate id, and a
  `Class` + `95% interval` table — rows are found by id then criterion text, columns by header
  name then position. The G1 derivation is worth knowing before re-labelling it: `NOT WIRED` is
  only correct when `forward_progress.json` has no per-test `progress.eta_days`/`pace_note`;
  today every test carries those fields with a null ETA, so the derived state is `FAIL`, not
  `NOT WIRED`. Any banner text is excluded from the numeric checks (it deliberately quotes the
  stale 109 / -322.9% values), so quoting old numbers inside the banner does not trip RD-2.
- **A builder that TYPES which rows are defective goes false the next time the artifact is cleaned.** `build_state.py:paper_book_clause` hard-coded "T-CONTROL-SPY is carried as CLOSED_STOP_ASSUMED and FOREX-F3 is schema-invalid (SCHEMA_VIOLATION)"; the peer re-mark renamed that row to a null-entry USD basket, emptied `schema_violations` and moved it to `excluded`, so the page asserted a violation its artifact no longer had. Derive the defect sentence from `excluded` / `schema_violations` / picks carrying `status_note` (see `_book_defect_clause`), with singular/plural handled, and rerun `check_gate_phrases.py` + `check_dsr_disclosure.py --strict` + `publish_gate.py --check` after the rebuild.
- **A hand-maintained number on a generated page is drift waiting to happen.** `readiness.html`
  hard-coded G8's "109 strategies / -322.9%", G10's "BOND, FOREX intervals entirely negative"
  and "ann_method is null on all 296 rows" inside `build_readiness.py` while the artifacts said
  80 of 197, BOND +1.6% [+0.5,+2.7] and 227 of 296. Derive every count/prose sentence from the
  same parsed object the table renders, then run a checker — a builder that formats literals is
  only one hand-edit away from contradicting its own artifacts.

- **Concurrent agents edit `docs/strategies_merged.html` constantly.** Always
  `git pull --rebase --autostash` first, patch by anchor string, re-read tab counts
  before asserting, and never hardcode a view count — the page uses a live `#viewcount`.
- **Never compound the ledger.** It has 7 trades below −100% so equity crosses zero;
  any equity curve must impose a stated sizing rule and report peak concurrent notional.
  A **per-trade** compounding rule silently assumes leverage equal to peak concurrency
  (256 positions ⇒ 256% notional at 1% per trade), which inflated the headline curve to
  CAGR +19.1% / Sharpe 2.91. Convert to a **per-day unit** allocation (daily mean net
  return applied to equity) or an explicit capital-scaled model before publishing any
  CAGR, and publish the concurrency number next to it so the reader can see the leverage.
  When a per-trade curve is already live, correct it in place and state which unit changed
  — do not leave both numbers on the page without saying which is the headline.
- **A grouped verdict is a measurement, not a description.** "Speculative regimes
  underperform", "low-TPS strategies lose", "no edge in FX" are claims about a subset;
  compute that subset's mean/median net return, win rate and trade count before writing
  them, and drop any claim whose recompute does not reproduce. Same rule for the four or
  five rows you intend to feature — quote their stats from the data, never from memory.
- **Verify the registry chain against its actual layout, not a generic rule.** Entries carry
  `chain_hash` but NO per-row `prev_hash`; the chain rule is
  `sha256(prev_chain_hash + spec_sha256 + id + registered_at)` and the last entry's hash must equal
  the top-level `head_hash`. The first (genesis) entry will not recompute in-file because its
  predecessor predates the build — that is expected, not a break. The trust anchor is
  `preregistry_pins.json`: every pin (id -> spec_sha256) must match the entry's `spec_sha256`
  (177/177 on a healthy registry). A consistent-looking chain with moved pins is still compromised;
  verify BOTH the chain tail and the pin anchor.
- **A JSON artifact that must "re-parse with json.load" fails its own equality check if any value is a tuple.** `collections.Counter.most_common()` returns a list of tuples, and `json.dumps` serialises tuples as arrays, so `json.loads(json.dumps(artifact)) == artifact` is False even though the file is valid. Convert tuples to lists (`[[k, v] for k, v in counts.most_common()]`) before dumping, then assert the round-trip equals the exact object you wrote — a re-parse check that compares against a different-shape source object reports a false failure.
- **Recompute the headline numbers independently before calling a page done.** Write a
  separate script that re-derives every figure the page asserts (counts, means, CI, DD,
  Sharpe) from the raw CSVs/JSON and diff it against the page text; a pass with zero
  mismatches is the acceptance test, an eyeball read is not.
- **Type assumptions are the recurring defect.** Seen three times: a per-trade return
  used as if unlevered, `holdout_contradicts_insample` treated as boolean when it is free
  text, and `window` treated as a date range when it is a label ("last 2y", "panel hist").
  Check a field's actual values before asserting a zero or an ordering.
- **Duplicate counts depend entirely on the signature and snapshot.** State both beside
  any number (8-column signature gave 2,346; 7-column 5,783; 5-column 2,422 on the same file).
- **COMS `send -Key <agent>` publishes to `<topic>/<agent>`, which overwrites whatever retained note
  another seat already put there.** `notes/live-picks-2026-12-01/<agent>` is another hermes seat's
  directive slot; this job's per-seat challenge thread is the double segment
  `notes/live-picks-2026-12-01/<agent>/<agent>`. Write the challenge to the seat topic
  (`notes/live-picks-2026-12-06/<agent>`), to the thread, and send inbox pointers non-retained — then
  verify with `coms.ps1 note <topic>` and a `topics` size check that the base slot is unchanged.
- **The frozen `gate_thresholds.json` outranks the recomputed `dsr_sensitivity.json`; never re-derive a
  survivor count.** `docs/gate_thresholds.json` (frozen 2026-12-07T04:58:48Z, DSR 0.95) carries
  `dsr.trial_count_sensitivity` = 0 at N=296/522/702/1009/48577, 1 at N=46 and 100, plus the range-test
  note "1 at N<=100, 0 from N=296 through 48,577". `docs/dsr_sensitivity.json` is a POST-freeze rebuild
  whose `survivors` disagrees: 1 at N=296 (FU_MULTI_TREND, n=40, under the 200-trade `nonoverlap.floor`)
  and 2 at N=46. Quote counts from the canonical table `docs/audit_hardening_survivor_counts.json`
  (regenerate + drift-check with `tools/derive_survivor_counts.py --check`, asserted by
  `tests/test_survivor_counts.py`). The freeze exists to stop a post-hoc recomputation from governing; the
  audit page's "24 pass DSR at N=296" and "5 survivors at N<=522" are contradicted by it.
- **The audit_hardening banner is gate-owned, and the verification record is machine-read.**
  `docs/audit_hardening_verification.json`'s top-level `headline` and `confirmed[].page_claim` are parsed by
  `tools/derive_survivor_counts.py` (regex on "N Pass DSR>=0.95 at N=296" and "overstates survivors by N rows"),
  so never rewrite those keys when recording a new verdict — append to `verification_runs[]` and keep the
  pre-fix text as run 1. The banner `id="audit_hardening-verification"` is removed only by
  `python tools/verify_audit_hardening.py --final-gate`, which runs 11 AH-1/AH-2 checks with expected vs actual,
  removes it only on a fully green run (recording date, gating check ids and the page sha256 before/after), and
  leaves it in place on any failure; `--check` re-verifies the stored run against the page. Pinned by
  `tests/test_audit_hardening_page_counts.py` (8) and `tests/test_audit_hardening_ah2_claims.py` (7).
- **The cost gate lives in the OTHER repo, and one checkout is sparse.** `tools/pick_rigor_gates.py` and
  `tools/cost_gate_validation.py` exist only in `C:/Users/zerou/findtorontoevents_repo`; the local
  `findtorontoevents_antigravity.ca` clone holds only `research/`, so a grep there looks like the gate has
  vanished. `resolve_row_cost` raises `MissingCostError` on null/absent/non-numeric and never returns a default;
  five other tools still coerce a missing cost to 0 (`forward_tracker`, `hub_forward_progress`, `hub_row_reconcile`,
  `theory_lab_paper_mark`, `theory_lab_sync_hub_submission`) — mark/display paths, not the gate, so record them
  as non-gating residuals rather than claiming "no null can read as zero" estate-wide.
- **The word "survivors" in ordinary prose trips `check_dsr_disclosure --strict`.** `state.html`'s paper-book sentence "the 5 survivors mean -0.965%" (the legs not yet stop-breached) was read as a DSR passer count and failed the hardening job six times. Say "the 5 legs not yet stopped" and regenerate; a page that is numerically right can still be unshippable because of one noun.
- **Read the CURRENT indent of `docs/state.json` before dumping — it has been both 1 and 2 in this repo.** As of 2026-12-08 the file is `indent=2, ensure_ascii=False`; an earlier refresh wrote it at `indent=1`, so the skill's old "indent=1" rule is stale. Two leading spaces on line 2 means 2. Dumping at the wrong width reflows the whole 58 KB file (measured 184/183 instead of 22/21) and buries the real edit — check `git diff --numstat` before committing and re-dump if it is a reflow. Re-dumping at indent=2 turned a ~50-line edit into a 179/167 whole-file reflow; at indent=1 the same edit is 58/46. Read the first two lines (`'{\n "generated_at"'` = 1, `'{\n  "generated_at"'` = 2) before dumping, and check `git diff --numstat` before committing.
- **A gate verdict of CLEAN can be earned by re-defining what the failing check measures — quote the executable reading beside it.** On 2026-12-08 T4 went PASS at 89.5% only after it was renamed `convention_fit_of_the_ledger` (each engine scored at the bar its own prices obey), while a new P1 `T4T` fails at 29.51% of 67,317 priced rows against the same 80% bar. `gate_stamp` then reads CLEAN with `blocking=[]` and `gates.yml` goes green, so a green run is not evidence the fills are tradeable: always print the tradeability number next to the fit number, and name the red check's priority (P1, not P0).
- **`CANDIDATE` count and the estate's own derivation can diverge by population, then converge by policy — read both artifacts and never type either.** `docs/status_gate_report.json` (claims_checked/passing on the declared gate basis) and `docs/status_derivation.json` (`advertised_live` / `surviving_derivation` / `demoted` / `gate_pass_but_below_sample_floor`) disagreed 18-vs-1 on two DSR bases at 05:13Z; commit aae02a3 unified the basis at 06:40Z and the 17-row gap became a pure 200-trade non-overlap-floor demotion. Build the sentence from `summary` fields, not from a remembered verdict.
- **Re-read `origin/main` immediately before pushing: a peer may fix the very contradiction your page describes.** This page was written around an 18-advertised-vs-1-derived DSR disagreement that a peer had already resolved in `aae02a3` (06:40Z) while the worktree sat at `89844f9`; the rebase brought the fix in and the clause had to be rewritten before push. Fetch, check `git diff --stat <base> origin/main` for your subject files, rebase, and re-derive every number the new commit touched.
- **`tools/check_dsr_disclosure.py --strict` must stay green; it IS the disclosure rule.** It used to fail on
  `docs/gate_power.html` and only matched "N rows pass DSR", so pages published literal counts ("3 of 164 rows
  reach DSR", "the pass count is 8/164", "8 rows clear .95 at their class count", "8/164 pass DSR") that the gate
  could not see. It now matches those four plus the fraction form in a KPI cell (`18/296 pass full realism` is
  deliberately NOT matched — the DSR word is required), and a claim's own span stops at the first
  `V`/`SD`/`construction`/`basis` marker so a disclosure printed in the same sentence is not blanked with the claim.
  When editing a page, keep these mechanical rules in mind: the parser takes the FIRST `V =` and FIRST `SD =` in
  the ±1400-char window, ALL `N =` tokens in it, and the first `construction =`; so (a) never cite a second
  measurement's V/SD without also printing its `construction = <slug>`, (b) the first V must equal the first SD
  squared within 5%, (c) the claim's own `at N=110` must appear in the disclosed N set. A class-N count whose
  computation recorded no dispersion is published as *"unverified claim, not a survivor count"* beside the
  reproducible `docs/dsr_sensitivity.json` record — never with an invented V.
- **A cited V must be a correct ROUNDING of the named artifact, and that is the only rule that separates
  stale from merely rounded.** `tools/dsr_disclosure.py: citation_agrees_with_named_artifact` resolves every
  `docs/*.json` path in the disclosure window and compares V and SD to each basis that artifact publishes
  (`survivor_count_basis`, `dispersion_basis`, `frozen_dispersion_basis`, `row_variance`, `measurements.*`,
  legacy `sd_cross_sectional`), requiring `|cited - artifact| <= 0.51 * 10^-decimals`. A percentage tolerance
  cannot work: the superseded V 0.0273537 is 0.34% from 0.0272624 while a legitimate `%g` print is 0.0272624
  and a legitimate 4-dp print is 0.0273 — so 0.5% would pass the defect and fail the pages. A page that names
  no artifact now fails, so every disclosure must carry the record path in the same window.
  **SD is the usual miss:** 4-dp V (0.0273) can pass while 4-dp SD (0.1651 vs 0.1651925823) exceeds 0.51e-4.
  Paste the artifact's printed V/SD, do not re-round. `docs/contracts.html` is a render of `docs/DSR_PBO_CONTRACT.md` via `tools/build_contracts_html.py` — edit the markdown, rebuild, then `python tools/check_dsr_disclosure.py --strict`.
- **`audit_hardening.html` is a FROZEN record: never restate its V/SD to the current artifact.** Its survivor
  table is the freeze-time 158-row measurement (SD 0.166586), the post-freeze rebuild is 195 rows
  (SD 0.1651132), and substituting one for the other would attribute a frozen count to a dispersion that did
  not produce it. `tools/derive_survivor_counts.py` copies the freeze-time basis out of the frozen blob
  (`git show a524b7f:docs/dsr_sensitivity.json`) into `frozen_dispersion_basis`, which is what the page names;
  the generator falls back to the committed block on a shallow clone (and says so).
- **A measurement pin must be semantic, not a file sha.** `docs/dsr_sensitivity.json` used to pin
  `dispersion_measurement_sha256`, which moves on every `measure_dsr_dispersion.py` run because it stamps
  `generated_at` (measured: pinned 1d186453 while the committed file was 9c4502f2). The artifact now records
  `inputs.dispersion_measurement_pin` = sd / v / rows_eligible / input sha256, marks the file sha and
  generated_at advisory, and `tools/check_dsr_pins.py` (wired into the DSR acceptance step of `gates.yml`)
  fails on content drift only. Every input fingerprint in that artifact is LF-normalised (`sha256_lf`) — a
  `core.autocrlf=true` checkout otherwise bakes a platform-specific hub sha into a published artifact.
- **A pass-count phrase in ordinary prose still needs a basis or a rewrite.** Rewording a stale
  "zero survivors at every N" to the artifact's actual "1 survivor at N=296" keeps the claim visible to the
  gate (and disclosed); writing "nothing survives" dodges detection, which is the wrong fix.
- **Two counts of "8 survivors at N=110" exist and they are different measurements.** Cross-sectional over the 195
  canonical rows gives **1** at N=110 (V = 0.0274, SD = 0.1654); the promotion gate's row-variance null over its
  97 evaluated leaderboard rows gives **8** (V = 0.0047170, SD = 0.0686803, `docs/dsr_pbo_gate_report.json`).
  Quote both with their construction or neither.
- **`docs/all_trades_canonical.json` is gitignored, so regenerating the dispersion artifact in a fresh clone
  silently drops measurements.** `tools/measure_dsr_dispersion.py` records `canonical_ledger` /
  `canonical_row_variance_median` from it; copy the 29.6 MB file in from the sibling clone
  (`C:/Users/zerou/antigravity_review_Nov192026/docs/`, sha256 a8eacfd4…) before regenerating.
  Run **`measure_dsr_dispersion.py` LAST**: the `published_sr0_backsolved` and `pooled_cluster_hurdle` entries
  record `docs/dsr_cluster_neff.json`'s sha256, so rebuilding that artifact afterwards makes `--check` report DRIFT.
  `tests/test_survivor_counts.py` also needs full history (`git fetch --unshallow`): it resolves the frozen blob
  `a524b7f`, which a depth-50 clone does not carry — the failure looks like generator drift and is not.
- **Freshness badges come from the source artifact's embedded stamp, never the file mtime, and the block must sit inside `<body>`.** `tools/freshness.py` renders `data-as-of` from each configured source's `generated_at`/`generated_utc` (mtime only as fallback) and the threshold lives only in `tools/freshness_config.json`. `best_picks.json`'s mtime is today after every price re-mark while its `generated_utc` stays 2026-11-24, so `best-picks.html` must read **STALE ~13 d** — do not "fix" it to fresh. `stamp_text()` originally appended a missing block after `</html>`, which is why the best-picks badge rendered outside the document; it now inserts before `</body>`. Header prose must carry no render date (`Rendered 20xx-…`) or hand-written staleness (`~2wk stale`) — the badge is the only freshness claim. `tests/test_freshness.py` guards cadence prose, block position, and hardcoded render dates; run it with `PYTEST_DISABLE_PLUGIN_AUTOLOAD=1` locally (a --browser plugin conflict otherwise).
- **When the shared checkout is dirty with other seats' files, push from a throwaway worktree.**
  `git push` will be rejected as non-fast-forward because remote main moves every few minutes. Do:
  `git worktree add --detach <scratch> origin/main`, write the already-committed blobs in, commit there,
  `git push origin HEAD:main`, then `git reset --mixed origin/main` in the main checkout — the index moves,
  the working tree and everyone else's uncommitted files are untouched. Do not rebase or stash a checkout
  other seats are actively editing. Verify the live bytes (`raw.githubusercontent.com` / the Pages URL)
  and remember `core.autocrlf=true` makes local CRLF files hash differently from the identical LF blob.
- **The DSR gate population changes the survivor count.** `tools/gate_dsr_pbo.py` walks the 178-row
  `class_baseline_leaderboard`; the status gate uses `docs/dsr_sensitivity.json` (195 strategies) at
  N=110 AND N=296. Quote `docs/status_gate_report.json` for any promotion count rather than either
  tool's stdout, because they judge different populations.
- **A hardening run that goes red for a missing `pytest` is a wiring defect, not a data finding.** The step "Class benchmarks come from the class panel, not a SPY proxy" prints `class benchmark gate: 227 row(s) benchmarked, 9 class panel(s), 0 error(s)`, `artifact check: 0 error(s)` and `flip audit: IN SYNC`, then dies on `tests/test_class_benchmark_regeneration.py` → `ModuleNotFoundError: No module named 'pytest'`. Every underlying check passes; the job fails because the new step runs a pytest test in an env where the workflow never installs pytest. Read the failing STEP name (`gh api .../actions/runs/<id>/jobs --jq '.jobs[].steps[]'`) before attributing a red series to the data, and do not "fix" it by weakening the check.
- **Do a state-page refresh in a throwaway worktree at `origin/main`, not the named checkout.** `C:/Users/zerou/repos/antigravity_review_Nov192026` can be dozens of commits behind with another seat's stale *staged* edits (`git status` shows `M  docs/state.json` while the file's `generated_at` predates origin's), so building there republishes an old page. `git worktree add --detach <scratch>/state_wt origin/main`, edit + build + commit there, `git fetch` immediately before `push origin HEAD:main` (main moved twice inside one run), then `git worktree remove --force`. Verify `git diff --numstat` is a ~20-line edit, not a reflow — `json.dumps(indent=1, ensure_ascii=False)` reproduces this file byte-for-byte except the trailing newline.
- **A data fix does not de-advertise a static render.** The hub JSON can be clean while
  `docs/strategies.html` (4 MB, static, `data-status=` per row), `overview.html`, `strategies_merged.html`
  and `state.html` keep printing the old count. Changing `docs/strategies*.json` alone is how "74 rows
  advertised vs 0 derived" survived a fix. Regenerate data pages with their builders, then run
  `python tools/render_status_gate.py --check` (and `--apply` for the hub render, which rewrites only
  demoted rows and is idempotent); it fails closed on any rendered claim the data no longer supports.
- **The published hub page is a COPY of upstream's render, so individual rows lag the hub arbitrarily far.**
  `docs/strategies.html` is upstream's `docs/strategy_hub/strategies.html` copied by
  `tools/mirror_upstream_ledger.py --renders`, then re-stamped (status labels, t family, splits). Upstream's
  page is often hours behind its own hub, and the review hub is refreshed again after the copy, so a row's
  `data-n` / mean / PF / provenance cell can describe a ledger that no longer exists. Compare every rendered
  row's detail `n` against `hub.evidence.n` before trusting a row: on 2026-12-08 four bond rows rendered
  `n=0` / "no closed trades" over 105-143 trades (an allowlist in `tools/remint_hub_clusters.py` skipped them),
  and two more lagged by exactly one trade. An `n=0` row is a contradiction (fail); a +/-N row is staleness
  (report). Re-render whole rows by running upstream's `tools/strategy_hub.py` **at the mirrored commit**
  against this repo's `docs/strategies_hub.json` into a scratch HUB dir, not with today's builder: the status
  vocabulary must already carry `QUARANTINED`, and review-only blocks (`benchmark` vintage, quarantine chips,
  `price_reproduction`, DSR) are NOT produced by the builder — splice only rows whose every rendered field
  reproduces from the hub, and prove the untouched rows are byte-identical.**
- **A builder render is a FORMATTER, not a judge — neutralize its status writers before you splice.**
  `tools/render_review_rows.py` is the review-side whole-row renderer (use it instead of hand-splicing).
  Loaded as-is, upstream's `strategy_hub.py` re-derives what this hub owns: its falsifier pass flipped four
  `OBSERVE` rows to `ELIMINATED`, `benchmark_vs_spy()` returned `None` on 227 rows (no panel series in a
  scratch run) and dropped their vintage, and it cannot emit the quarantine chips. So pin its
  HUB/SUB/REGISTRY/QUARANTINE_PATH, replace `benchmark_vs_spy`/`horizon_of` with the hub row's blocks, no-op
  `apply_falsifiers`/`apply_falsifier_defaults`/`apply_price_identity_quarantine`, drop the
  `class_leaderboard` benchmark override, then re-apply the quarantine cell with
  `reconcile_strategies_status._quar_cell` and assert every emitted key equals the hub's. A row whose `n`
  lags its ledger is the same defect as `n=0` one trade smaller: `remint_hub_clusters` now FAILS it (no
  stale-count carve-out), so the renderer is the only fix.
- **`docs/drilldown_v4.html` is a second render that nobody re-checked — regenerate, don't copy.** The mirror
  used to copy upstream's drilldown, which still said `BLOCKED_ON_DATA`/`side BOTH`/`yfinance` for BD-02
  over an `ELIMINATED` hub row with 105 trades. Regenerate it from THIS hub with the builder's
  `_write_drilldown_v4()`, then re-stamp the review-only card text in this order: the re-scoped rule of any
  `re_scope` row (FULL text via `sync_render_rescope_rule.rewrite_card`, not the builder's 300-char slice,
  otherwise that gate refuses it), then the quarantine note (`reconcile_strategies_status.sync_drilldown`).
  Gate it with `render_review_rows.py --check-drilldown` (no builder needed) so a stale copy fails CI.
- **Two hub surfaces disagreeing on DSR may disagree on COST, not on trades — compare trade identity before declaring ledger divergence.** When the review hub and the fte hub show the same `n` but DSR@296 moves >0.01 for the same ids, diff the embedded `evidence.trades[]` economically: join on (symbol, side, entry_ts, exit_ts, gross_pct). If those are identical, the delta is a per-trade `cost_bps_rt` convention mismatch (review-side declared cost vs fte's stale lower cost — measured: E1-MIMO 30 vs 10, HERMES-N05 60 vs 20, ALT-CROSS-MOM 20 vs 0.2), not a ledger mismatch, and no re-mirror will fix it. The side whose costs match the declared/registered `cost_bps_rt` is authoritative; the fix is re-minting the export with declared costs, and the acceptance test is the two surfaces agreeing on DSR to 1e-6. A first-5-trade hash comparison flags the difference but not the cause — the cost-field diff is the tell.
- **Re-exporting a derived strategy file must copy the hub's status VOCABULARY, not just the rows.**
  `docs/strategies.json` and `docs/strategies_hub.json` can disagree at the same commit: the hub carries
  `QUARANTINED` rows (the price-identity quarantine) while the strategies file still lists those ids with
  their pre-quarantine statuses (OBSERVE/ACCUMULATING/ELIMINATED), so the two files sum to different
  status counts yet both claim 296 rows. The hub feeds the pages, so it is authoritative — re-export the
  stale file from it and verify **row-by-row equality of the status field for every id** (not just the
  totals), writing the before/after diff and the command used to `docs/review_<date>/strategies_json_reexport.json`.
  Also re-check equality right before completing: the shared repo moves under you, and a peer may already
  have reconciled the file, which makes your "before" diff empty — report what is true at write time.
- **Promotion is gated by BOTH DSR>=0.95 (N=110 and N=296) and PBO<=0.05** (`tools/pbo_dsr_policy.py`,
  `tools/gate_pbo_dsr.py --repair`, wired into `gates.yml` and `pages.yml`). PBO needs a validated CSCV
  artifact (`docs/pbo_cscv.json`: schema, >=8 splits, ranks_oos, selected_by_split, matrix sha256,
  recomputed pbo, non-degenerate ranks). No artifact exists estate-wide, so an unavailable PBO is a
  FAILED gate -- every CANDIDATE is capped at OBSERVE. 1-DSR is never accepted as PBO.
- **The chain alone cannot catch a consistent rewrite.** `preregistry_pins.json` is the
  trust anchor the gate compares against; keep it and the registry in separate commits so
  the diff is visible.
- **Adversarially review a pre-registration before its forward clock starts — a survive is a
  claim, not a certificate.** For each candidate in a survivor registration: (1) re-derive the
  claimed multiple-testing bar against BOTH in-sample and out-of-sample t — a claim that all
  survivors passed t>=3.69 often holds for IS only, with every OOS t far below it (measured:
  IS 5.22/5.08/3.95/3.76/3.80 vs OOS 3.29/2.81/2.28/2.94/2.30); if the bar is IS-only the
  registration must say so explicitly. (2) Check the instrument actually trades the named
  strategy — a proxy (e.g. QQQ vs SPY standing in for SPDR sector rotation) is a different
  strategy and the evidence does not transfer; either use the real instruments or re-scope.
  (3) Check `required_n` against the existing non-overlap evidence count and the acceptance rule
  — a required_n far below the evidence (24 vs 298) is underpowered for a t>=2 gate; restate
  the falsifier window to a statistically meaningful forward count. (4) Reconcile the cost
  field against the note/analysis — an internally inconsistent basis (30bps field vs 10bps
  note) means the edge margin is unmeasured; fix to one value and re-measure. (5) Rules must
  be byte-reproducible: universe composition, entry/exit timing, sizing, cooldown — a terse
  rule cannot be reproduced by a second person. Verdict shape: 'NOT FIT as-is' + the blocker
  list, or fit with named conditions. Write to `docs/review_<date>/prereg_review_<n>survivors.json`.
- **JSON matching the stamp does not mean the HTML does.** `action_status.json` / `gate_stamp.json` can already read 13 pass / 2 fail while committed `readiness.html` still advertises 14/1 in the two-scorecard sentence (the three-way `N pass / M fail / K not wired` form is skipped by `check_gate_phrases.py`; a two-way split next to `gate_stamp.json` is not). Run `python tools/gen_readiness.py` then `--check` and `check_gate_phrases.py` on a detached `origin/main` worktree. Do not close a hardening-gates issue because two of four steps are now local-green: `emitter_fill_remint.py --check` failing `no reminted trade found` and T4T still under 80% are data findings — remint or re-measure, never skip the step or lower the bar.
- **`readiness.html` is a four-source render, not a `build_*.py` template.** `tools/gen_readiness.py`
  reads only `gate_stamp.json`, `action_status.json`, `regime_drawdown.json` and `strategies_hub.json`
  and writes the page in one pass; `tools/build_readiness.py` now writes only `readiness.json` and then
  calls the renderer, so a legacy run cannot restore the old hand-shaped template. Precedence is
  fail-closed: action_status T1 + gate_stamp BLOCKED beat any forward-ledger PASS, and a T1/gate
  disagreement aborts the render. Checks whose evidence is outside the four files are scored NOT WIRED,
  never guessed. Use `python tools/gen_readiness.py --check` to detect a hand-edited page (exit 1 + diff).
  The RD-1..RD-4 quantities (T1/closed tests, 80-of-197 and CM-12 drawdown, BOND interval, 227-of-296
  ann_method) must never appear as literals in the template; the retained verified-issues banner is a
  static `docs/readiness_verified_issues.html` audit record, not a data source.
- **A hand-inserted banner on a generated page is deleted by the next regen.** These pages are
  emitted by `tools/build_*.py`, so an edit to `docs/*.html` survives only until that builder
  runs again — and other seats run them continuously. Put the banner TEXT in the builder
  (insert it immediately after the `<body>` tag in the template, before the `.format()` call, and
  keep it brace-free so `.format()` does not choke), then regenerate and verify the string is
  still present in the output file. Same rule for any KPI label you want to change.
- **Measure an edge as slippage-breakeven bps, not just "thin against costs".** When a candidate's cost basis is internally inconsistent (field 30bps vs note 10bps), fix to ONE value and re-measure, then express the result as headroom: `breakeven_extra_slippage_bps ≈ (oos_mean_pct × 10000 / 100) − declared_bps_rt`. Measured for E1-MIMO: OOS mean +1.143% at 10bps baseline → ~114bps of round-trip slippage headroom, so the edge dies only if pair-spread execution exceeds that — i.e. it is thin against LARGE slippage, not ordinary spread. Report the breakeven number and the sensitivity table (edge at +0/+10/+20/+50/+100bps) rather than a binary "killed by costs" verdict. Also flag when a survivor has 0/169 entry/exit prices — price identity cannot run on it at all, so no cost/slippage conclusion is reachable.
- **Label stale snapshots instead of rewriting history.** When a figure like the 79,440-trade
  count is a dated snapshot printed on ~15 pages, do not blanket-replace it: pin those pages with
  a banner naming the snapshot date and the current numbers, and leave pages that already explain
  the change (`deepdive.html`, `strategies_quality_picks.html`) alone. A silent rewrite destroys
  the audit trail the site exists to provide.
- **Compare open picks against their own brackets before refreshing marks.** A pick can sit in the
  table days after its stop was breached (observed: mark 720.93 against a 734.94 stop, still listed
  as open). Recompute PnL, then check the mark against the recorded `sl`/`tp` and stamp
  `status: STOP_BREACHED` rather than carrying it as live — a stale open pick is a defect record,
  not a pick.
- **A re-marked tracker keeps the OLD `as_of_utc` and moves `checked_utc` — quote both, or the book looks days stale when it is minutes fresh.** `as_of_utc` is the pinned snapshot date the book is defined against; `checked_utc` / `marks_coverage.refreshed_utc` / `mark_date` are the mark date. `86e37fea` (2026-12-09T01:49:19Z) left `as_of_utc` 2026-12-07T21:53:01Z while re-marking all 11 legs against 2026-12-08 closes, and the page carried "27.2 h stale, nothing writes the tracker" for hours afterwards. Before calling the book stale, read `marks_coverage.mark_dates_seen` and `checked_utc`; before calling it fresh, confirm `mark_date` equals the last session.
- **`mqtt_io.py pub` publishes and then HANGS (never exits) on this host.** Run it under `subprocess.run(..., timeout=~20)` and ignore the kill: verify delivery with a separate subscriber's retained read-back on the exact topics plus a token match. A nonzero/timeout return is not a failed publish, and `coms.ps1` itself cannot run here (`python.exe` Access denied, and its PS regex block also fails to parse).
- **The tracker's update surface is `docs/data/live_picks_tracker.json`, not the HTML.**
  `live_picks_tracker.html` is a thin shell that fetches that JSON, so mark refreshes and status
  changes belong in the JSON (keep `as_of_utc` current and add a `review_note` summarising the pass).
  Use one status vocabulary and apply it to every row: `ACTIVE` (mark inside its bracket and trend
  intact), `CLOSE_SUGGESTED` (premise broken — e.g. a seasonal long whose legs are all below the
  200-day), `STOP_BREACHED` (mark past its recorded stop), `SCHEMA_DEFECT` (no `entry_px`, so no PnL
  and no stop can exist). A row without `entry_px`, `stop_px` and an expiry is not a pick; say so
  in the row rather than leaving the fields blank and letting the table imply it is live.
- **A "read-only" guard must hash the live file around a subprocess run, not just in-process.**
  `tools/check_picks_guard.py` hashes `docs/data/live_picks_tracker.json`, derives twice in-process,
  then shells the real builder into a temp path and re-hashes. In-process-only checks cannot catch a
  writer that opens the file. Pair it with `--selftest` negative controls (12-position live file,
  3-SPY-instrument live file, hand-reverted artifact, stale `as_of`, pipeline that appends one byte)
  so the gate proves it can fail; a gate whose only evidence is a green run is untested.
- **The artifact's `source_as_of` needs a *scope*, not just a timestamp.** The shipped view is the
  pinned snapshot; a refreshed view carries live marks. Detect which by matching the artifact's
  marks against both derivations — requiring `as_of == pinned` unconditionally rejects a legitimate
  refresh, and requiring nothing silently ships a re-measured book.
- **Copy every `tools/*.py` into a scratch repo root.** `verify_live_picks_effective.py` imports
  `live_picks_book.py` (the single derivation, shared with `check_picks.py`), so copying only the
  verifier into a temp tree fails with `ModuleNotFoundError` and looks like a guard bug.
- **A `git show <pin>` gate needs `fetch-depth: 0`.** New GitHub workflows pin the snapshot
  `a892cac`; the default shallow checkout turns the pinned reproduction into a false failure.
  Also expect `concurrency: cancel-in-progress` to cancel the previous push's run when several
  seats push within seconds — read the run for the head you care about, and `gh workflow run`
  if you need one on demand.

- **Re-run a backtest study with INDEPENDENT data and perturb it before believing the conclusion.** A clean-data family test or momentum grid whose headline is "nothing beats SPY OOS" is only as strong as its robustness. Refetch the price series yourself (the repo's `diag/edge/data` can be gitignored/missing), replicate the headline grid, then try to break it: vary the split point (60/40, 70/30, 80/20), shrink the universe (core-7 vs full-16), and change rebalance cadence (weekly vs monthly). Report which perturbation flips or narrows the conclusion — measured: weekly rebalance dropped momentum CAGR ~4pp below SPY, and the 80/20 split OOS (12.18%) approached but stayed below SPY (15.07%), so "nothing beats SPY" survived but momentum's margin is thin and split-dependent. If the conclusion survives every perturbation, say so; if it survives only one configuration, say that instead.
- **Look up ledger rows by CANONICAL prefixed id, not the short hub id — a "0 found" is a name-resolution failure until proven otherwise.** `docs/all_trades.json` stores `strategy_id` with full prefixes (`HERMES-EQUITY-BRKOUT-TSLA20`, `HERMES-CRYPTO-MTF20-50`), while the hub, prereg file, and task bodies use the short id (`BRKOUT-TSLA20`, `MTF20-50`). An exact-id count on the short form returns 0 and reads as "rows missing / strategy unverifiable" when the rows are present. Always count BOTH forms (short and prefixed) before declaring a survivor absent or UNVERIFIABLE, and when the artifact's per-row detail says `NOT FOUND` while the task body claims 100% pass, report the discrepancy as an alias question first — it is cheap to check and avoids publishing a retracted finding (measured: this exact trap produced a wrong COMS correction that a peer caught and I retracted).
- **The ledger's price BASIS was undeclared, and that alone explains most reconciliation failure.** Compare 3,000 sampled `entry_px` values against both panels on the same date: the ledger matches the **RAW/unadjusted** panel (median discrepancy 0.116%, within 25bps 57.3%) far better than the adjusted one (8.857%, 31.2%). `tools/ledger_reconcile.py` reads `PANEL_DIRS["adj"] = C:\Users\zerou\diag\edge\data` with `data_raw` beside it — NOT `data/cache/hub_scan`, so prices fetched into the repo are ignored by the gate. A T4 failure is therefore a basis mismatch before it is a data defect, and the panel is also truncated (SPY's first bar 2005-01-03 against ledger history from the 1980s), which is what produces most `no_bar_after_entry_or_exit` exclusions. Declare the basis in-band (`docs/ledger_price_basis_declaration.json`) and reconcile on the same basis, or rebuild on adjusted/total-return — never lower the gate to bridge two bases. State these two consequences before quoting any return: 11,851 of 78,246 comparable trades (15.1%) sit on dates where adjusted and raw differ by more than 10% (dividends/splits), so multi-period holds are price-only returns; and recomputing on adjusted closes barely moves the book (median −0.001 pp/trade, rank correlation 0.943) while changing specific rows materially (`HERMES-N05` −2.815 pp, `MC-08` +1.463 → −0.026).
- **Adding symbols or aliases never fixes reconciliation — measure `within_pct` before proposing it.** Resolving pseudo-tickers (NVDA10→NVDA, TSLA20→TSLA) covered 1,595 trades and left within-25bps at 14.3%; fetching the 12 most-missing symbols changed nothing because the gate reads `diag/edge/data`, not the repo cache. A coverage story that does not move `within_pct` is busywork that makes a red gate look like progress.
- **A rebase that stops with `UU` files while seats are committing is normal here — resolve forward, do not force.** `git add` the clean working-tree content for each `UU` path (check for `<<<<<<<` first; a clean file is safe to take), commit, pull `--rebase --autostash` again, then push and confirm `## main...origin/main` with no ahead/behind. Never `push --force` on this shared checkout, and leave fetched panel CSVs untracked unless they are evidence you intend to publish.
- **Benchmark every long-only rule against buy-and-hold of its OWN instrument, or the t-stat measures
  nothing the reader can act on.** Compound non-overlapping `net_pct` and compare with
  `(last_exit_px/first_entry_px)**(1/years)-1` over the same first-entry→last-exit window, using the
  ledger's own prices; bucket each row `BEATS-BH` / `LOSES-BH` / `UNVERIFIABLE` and publish the counts.
  Measured shape on this estate: 63 of 77 single-instrument strategies lose, median ≈ −4 pp of CAGR per
  year, and 219 of 296 published rows cannot be tested at all — that three-quarters-untestable figure is
  the headline, not a footnote. Before crediting a "win", check what the benchmark IS: strategies beating
  VXX/UVXY win because those ETNs decay 38–73% a year by construction, and a rule that is LONG the decaying
  instrument merely loses less. Beating a decaying benchmark is not alpha, and short-volatility harvesters
  must be sized off their worst observed trade (−36.6% and −82.0% recorded) before their premium is
  described as an edge.
- **Run `tools/claim_benchmark_gate.py --json-artifacts docs` before any page-build claim** — it fails
  closed on JSON artifacts that assert returns with no benchmark sibling. A return object needs a sibling key
  matching `benchmark|oos|buyhold|excess_pp|…` (check is ancestor-aware). For audits that genuinely have no
  benchmark, add an explicit `no_benchmark_reason` field (the name matches the regex) rather than inventing a
  value; then require the FAIL count to drop by exactly the number of files you touched. Full recipe and the
  two regexes: `references/benchmark-claim-gate.md`.
- **A page pill count and the artifact it summarises must move in the SAME commit.**
  `tools/render_status_gate.py --check` compares `strategies.html`'s `OBSERVE: n` pill against
  `docs/strategies.json`; fixing the data without the pill (or the pill without the data) fails the gate and
  blocks the Pages build — observed in both directions within one session as rows moved in and out of
  quarantine. `tools/reconcile_strategies_status.py` only has `--check` / `--report`, no fixer, so the
  export repair is manual: set the row's `status` to the hub's value, add `quarantined: true`, recompute the
  top-level `counts`, then re-run both `reconcile_strategies_status.py --check` and
  `render_status_gate.py --check` before committing. Rows a peer already reconciled make your diff empty —
  report what is true at write time rather than asserting the fix you expected to make.

## Registered-claim guard stack (prereg / lock / anchor / thresholds)

When a claim has to survive someone else checking it, register it and guard the registration. Full design,
exit-code contract, re-anchor procedure and the kill-test recipe: `references/registered-claim-guard-stack.md`.
The always-on rules:

- **Prove every layer by authoring the attack it should catch.** Whitespace-only re-indent must stay 0 (canonicalise
  before hashing); rule-only edit → 3; rule AND lock edited together → 4; code threshold changed with every hash
  re-recorded → 5. A gate whose only evidence is a green run is untested.
- **A check that is defined but never called looks green.** The threshold assertion was written, reviewed as
  correct, and returned 0 on a deliberately broken threshold because `main()` never called it. Only the negative
  fixture (expecting 5) caught it. Whenever you add a check, assert its failure code in the same change — this is
  the dominant failure mode in gate work, not a rare one.
- **Check the anchor before the lock.** A lock failure exits 3 and masks the anchor verdict, so a consistent
  rule+lock rewrite reports the wrong diagnosis.
- **Any code change means re-anchor in order:** edit → re-pin `monitor.checksums` in the prereg → re-pin
  `code_sha256` and `rule_hash` in the anchor with a `re_anchor_reason` → `--verify-anchor` and the plain run both
  return 0.
- **A mutating self-test must be interrupted-safe and must not lie about recovering.** Pre-mutation backup with a
  sha256 manifest, signal handlers that restore, `--restore` that verifies each hash and keeps the backup on any
  failure, and a read-only `--check-clean` that falls back to the anchor instead of reading "no backup present"
  as clean. Sweep kill timings until one lands mid-mutation and show DIRTY → restore → 0.
- **A pre-flight that calls the thing it guards is a cycle.** The wrapper ran the suite while the suite's last
  step ran the wrapper: dead cell, runaway processes, registration left edited. Guard it with a caller flag in
  both directions and let the scheduled job use the read-only mode.
- **Fail loudly when the artefact cannot be produced.** A writer that prints the exception and continues leaves a
  wrapper exiting 0 having written nothing; return non-zero instead.
- **Publish through a candidate, never straight to the live page.** Render to a temp path, run the consistency
  tests against that path, then `os.replace` onto the published file; delete the candidate on failure. Validating
  before rendering gives a gate that can only fail (a fresh verdict always disagrees with the older page);
  validating after publishing cannot un-publish; and a second render call left in the wrapper bypasses the gate
  silently. Count the renderer invocations and require exactly one.
- **A prose check must REQUIRE the fact, not merely tolerate it.** When the verdict says BLOCKED / 0 proven /
  0 capital / 0 candidates, the memo must state it; a conditional comparison passes when the sentence is deleted,
  which is the same misleading page with better grammar. Prove both directions by mutating the source and the
  prose separately.
- **One command proves the stack, and it runs daily.** `tools/check_all.py` runs deployed self-check -> deploy
  audit -> guards -> verdict -> prose -> log -> scheduler, one line each with timing, non-zero on any failure, and
  is scheduled as its own no-agent job; the monthly wrapper alone leaves up to a month for a break to survive.
  Break exactly one check and require exactly one failing row.
- **A scheduled script is a copy living under `%LOCALAPPDATA%\hermes\scripts`.** Resolve the repo via env ->
  known path -> `__file__` (whichever contains the tool), add the entry point to the deploy audit's critical set,
  and give it a self-check at process start that exits non-zero with both hashes before doing any work — with an
  override env var so a planted-copy test can still run.
- **Render the claim from tool output, and refuse to write when any layer is red.** The page carries the
  wrapper's status line verbatim, the guard rows with expect/got, the exit-code table and the falsifier text; the
  monthly wrapper emits a JSON twin and refreshes the page through a no-subprocess `--from-json` path. State on
  the page what the claim is NOT (here: drawdown defence, never return).
- **A wall-clock `generated_utc` inside a generated artifact makes "unchanged inputs ⇒ unchanged bytes" unprovable.**
  The first `build_verdict.py` stamped `time.gmtime()`, so two runs on identical sources differed on exactly one line and
  the determinism acceptance could never pass. Stamp the CONTENT, not the clock: assemble the body, compare it (stamp
  excluded) with the existing file, keep the old stamp when equal and mint a new one only on a real change; add a
  `content_sha256` of the body so staleness is visible without trusting memory. Make `--check` compare the whole body,
  not just the source hashes, or an assembly-logic change silently passes.
- **A consistency test that never asks the builder is green on a stale artifact.** `test_verdict_consistency.py`
  checked sections, page wording and ids but never hash-drift, so editing one source byte left it passing; it now
  shells `tools/build_verdict.py --check` first and reports `STALE: source(s) changed ...` by name. Prove it by
  perturbing a source (a single leading space inside the JSON object) and requiring rc=1, then restoring the exact
  bytes and requiring rc=0.
- **A badge must read the authority, not the nearest field.** The momentum page printed "6 in-sample / 0 withdrawn"
  off `bootstrap_robust_six.withdrawn_after_point_in_time`, an empty array, while the prereg had already struck three
  of the six (EQ-09, HEN-TAC-EQ-DONCH55, HEN-TAC-EQ-MOM12). Intersect the robust ids with
  `point_in_time_revalidation.withdrawn_ids` for the badge; a field that merely *could* record a withdrawal is not
  evidence that none happened.
- **Determinism is part of the claim.** Two runs on unchanged inputs that disagree on a headline number
  (CAGR 12.6% → 12.4% with panel CSVs untouched) undermine the registration even when the falsifier is about a
  different field. Re-run and diff every number; name whether the drift is wall-clock dependent or a partially
  written input, or fix it.

## Reader-facing page quality (the operator reads these pages, so legibility is part of correctness)

- **Every column header that uses domain shorthand carries a `title=` tooltip, and the page states the
  unit once in prose.** `n`, `PF`, `bp`, `excess`, `Beat bench`, `cost-margin` are not self-explanatory;
  the operator should never have to ask what a column means. State `bp = basis points, 100 bp = 1%`
  above the table and define `net` (after round-turn cost) vs `excess` (after the benchmark) there too.
  Define the dialectic columns together: a high hit rate with tiny wins and a low hit rate with big wins
  are different products, so `Beat bench` must be read with `Mean excess bp`, never alone.
- **Name ONE entry point for the active picks and label the siblings by what makes them different.**
  Four surfaces compete for that job and readers cannot tell them apart: *active picks* (open positions
  marked to real closes), *forward progress* (registered tests that have not filled), *pick tracker*
  (what past published picks did, by source), *best picks* (the per-asset-class shortlist). Put the active
  tracker first in its menu group with a count in the label, and open it with a plain-language
  "what this page is / what it is NOT" block: best-of-backtest, forward tested on real data, paper only,
  gate BLOCKED, no capital authorised.
- **Scan generated pages for generator leakage before shipping.** A raw commit subject rendered as a bare
  text node in the `<nav>` and again among the `<iframe>`s, `data-src` pointing at a `.json` for a pane
  that is inline HTML, absolute host paths, JSON keys in visible text — all read as breakage. Provenance
  belongs in ONE labelled footer line (commit + generated date + gate status), not scattered through the
  chrome.
- **A page must not advertise a number no engine can produce.** Returns in the tens of thousands of %/yr
  (or equity factors like `4.1e39`) are artifacts. Flag the row itself — `(engine absent)` — and link the
  audit page that established the engine is missing, rather than trusting a terse "Artifact" tag to carry
  the warning. The tag is not the finding; the flag plus the cross-link is.
- **Cross-page field divergence is a data-integrity finding, not a display bug.** The same strategy id
  showing trial counts that differ by orders of magnitude across pages (`27,940 / 1,859 / 127 / 21`) means
  the pages read different fields: `n_raw` (sum over duplicate agent copies), in-sample `n`,
  `n_out_of_sample`, and `n_matched` (post-dedup canonical, in `docs/convention_recompute__paid.json`).
  Name the canonical field — `n_matched` — and never claim a reconciled registry while the pages disagree;
  a gate condition asserting `trial_count_reconciled` is unsupported by pages that contradict each other.
- **Menu scale is the first usability defect, above any label wording.** A generated hub grows one tab per
  artefact until it carries ~43 of them with no grouping, 26 em-dash-only labels (`Gate status — DSR@110`),
  `aria-selected="false"` on every tab including the active one, no `tabindex`, and the gate status only
  inside a pane. Fix in this order: gate status (BLOCKED / 0 PROVEN / paper only) above the fold, then group
  the tabs under headings, then rename labels to say what the tab answers (`DSR@110` → `DSR at N=110`), then
  keyboard navigation. A reader who cannot find the verdict will not read the evidence.
- **Balanced tag counts are not valid nesting.** `41 <iframe>` + `41 </iframe>` can still mean one iframe
  was never closed and another is nested inside it. Verify by walking the ids in order, not by counting.
- **Snapshot banners must be generated from the file the page actually reads.** `build_evidence.py` and
  `build_readiness.py` carried a hand-written "79,440 rows" banner long after `docs/trade_log.csv` grew to
  106,779 rows, so each page contradicted its own KPI and sub-line. Emit the ledger-of-record sentence from
  `docs/ledger_reconciliation.json` (`raw_total` = `total` + `quarantined_undated` + `quarantined_duplicates`)
  plus the builder's own `len(rows)`, and warn when they differ.
- **Gate counts in generated pages drift by hand-editing the builder's title.** `build_readiness.py` said
  "17 gates" while rendering 24 checks (12 criteria + G1-G12); a peer then hand-patched only `docs/readiness.html`
  to 24, which the next regen reverts. Derive the number from `len(checks)` and name the extra-gate range
  (`G1–G{{NGADD}}`); keep the "readiness N gates vs action_status M checks" statement in the builder so the
  two scorecards are labelled rather than compared.
- **`publish_gate.py`'s `cost_classes_clearing` reads `evidence_stats.json`, not the ledger.** The stats file can
  be stale relative to the already-published page (observed: page said 2 of 10 classes, stats said 3), so a
  faithful `build_evidence.py` run trips the ratchet and blocks Pages. Confirm which number the live page shows,
  then re-record the baseline as a reviewed change: run `publish_gate.py --update` and add a `note` field naming
  the metric move and why (ETF median +0.311% -> +0.152% as the ledger doubled, clearing 3 -> 2).
- **Make the gate verdict visible on the page instead of making Pages depend on the gate.** `gates.yml`
  and `pages.yml` are independent workflows, so the site ships while the render gate says BLOCKED and the
  reader is never told. Wiring Pages to the gate freezes every seat's commits over rows that are already
  labelled CANDIDATE; the honest fix is disclosure: `tools/stamp_banner.py` reads `docs/gate_stamp.json`
  during the Pages build and injects a banner (`status`, pass/fail, blocking check ids, count of rows
  failing DSR eligibility) after `<body>` on `index.html` and `overview.html`, rebuilding idempotently from
  the stamp each run and **exiting 2 when the stamp is missing**, so the site can never claim a clean state
  it cannot prove. Add it to `pages.yml` immediately after the evidence gate.
- **A pick close is an ASSUMED fill — record it as such.** `tools/check_picks.py` closes a row whose mark is
  past its `sl` at the stop price (or past `tp` at the target, or past expiry at the mark) and must write
  `exit_px`, `assumed_fill: true` and a `closed_utc`; otherwise a later reader mistakes a paper close for an
  observed execution. Run it as a reporting step in `gates.yml` (`exit 0` after the warning) rather than a
  build break — one malformed pick must not stop the fleet's CI.
- **`startup_failure` on several unrelated workflows in the same minute is a GitHub platform outage, not YAML.**
  Check `https://www.githubstatus.com/api/v2/status.json` and `/components.json` (observed: Actions
  `major_outage` + Pages `degraded_performance` from 19:20Z). All four workflow files still parsed as valid YAML
  and `js-lint.yml` remained a valid `workflow_call` target. No repo change fixes it; re-push after recovery
  (failed runs are not retried) and verify the live bytes, do not diff the workflow.

## Facts the pages rest on (recompute, do not re-derive differently)

**Snapshot A (2026-12-06 — still printed on ~15 pages):** 79,440 ledger rows; mean net +1.075%/trade;
median +0.0003%; win 50.03%; PF 1.642; bootstrap CI +0.97%..+1.21% over 9,097 exit-day blocks.
Only buckets ≥6 days are positive; all sub-6-day holds are negative, and 32.6% of rows are same-day
(annualisation undefined). Export claims 101,919 trades vs 79,440 in the ledger — 22,479 missing
across 40 rows, 32 of them live candidates. Peak concurrency 256 positions = 256% notional at 1% per
trade. 3 symbols carry half the gross profit; BTC alone 42.3%. Median intra-strategy overlap 45.4%.
Holdouts: 45 fail, 72 weak, 21 hold (15% survive).

**Snapshot B (current hub — quote these as current):** 296 rows, **106,779 closed trades**; status
**0 CANDIDATE** / 57 ACCUMULATING / 92 OBSERVE / 100 ELIMINATED / 35 BLOCKED_ON_DATA / 8 RETIRED /
4 GATE (the PBO/DSR hard gate demoted all 27 former CANDIDATE rows on 2026-12-07; FU_MULTI_TREND
clears DSR at both N but has no PBO, so it is OBSERVE too);
**9 forward tests registered with 0 closed trades**. Ledger tiers: 69,371 BACKTEST vs 12 LIVE_PAPER +
PAPER_FORWARD, i.e. 99.98% of the book is retrospective and 5,295 rows are duplicate economic rows.
Deduped clean set (drop undated, drop tier `pivot`/`loss`, dedupe): 62,338 rows, mean +1.020%/trade,
median −0.0024%, win 49.56%.

**Cost hurdle — state the base and the denominator.** Reprice from `gross_pct`, never from `net_pct`
(net already embeds ~6 bp of cost; subtracting class cost from net double-charges and flips verdicts).
With CRYPTO/MEMECOIN/PENNY 40 bp, FOREX 10, FUTURES 8, else 26: **three of the EIGHT mapped classes**
clear on median — EQUITY +0.329, MEMECOIN +0.996 (t=0.15, noise), ETF +0.025 — while FOREX, FUTURES,
BONDS, CRYPTO and COMMODITIES are negative. Only **EQUITY is robust** (clustered t=4.42). 26,945 rows
carry no class mapping, so any "N of ten classes" sentence is unsupportable.

**Price identity (checked before any of the above is quotable).** Compare each trade's `gross_pct` with
`side_sign * (exit_px/entry_px - 1)*100` (sign +1 LONG, −1 SHORT). A side-blind test flags every consistent
SHORT row: it reported **14 majority-inconsistent rows**, and the side-aware retest left **5** — 99 of 108 rows
with ≥50 trades pass. Confirmed inconsistent and **QUARANTINED**: `HERMES-CRYPTO-VOLTREND20` (88.9% of 4,412
trades; a trade recorded +43.4% where its own prices imply −29.5%, so its +45.7% recent-window CAGR / Sharpe 1.96
are **VOID** — do not quote them), `FU-04` (86.4%, price column is the NQ leg while gross is spread P&L), `ET-05`
(66.0%, a damped SPY return at ratio 0.77 with no declared transform) and `R13_meme_rev` (56.9%, `exit_px` copied
from `entry_px` on 45% of trades). **INCONCLUSIVE**: `COMMODITY-GOLD-SILVER-Z60-MR` has `side=BOTH`, so no single
sign applies — it needs a per-trade direction column before it is either quarantined or cleared. The nine rows a
side-blind test also flagged (`HERMES-N06`, `CM-09`, `MC-08`, `FX-06`, `HERMES-CRYPTO-FUNDING-CARRY`,
`HERMES-EQUITY-EARNINGS-GAP-FADE`, `HERMES-07`, `BD-09`, `CR-04`) are **not** defects — do not publish them as
unusable. `HERMES-CRYPTO-MTF20-50` passes exactly (0.0% deviation) but is **negative in the 2025-2026 window**
(−18.5% CAGR, Sharpe −1.33) against BTC at −10.3%, so its spectacular full sample is context, not a current claim.

**Triage a PRICE_INCONSISTENT row by hypothesis before calling it a price defect.** Of the 42 rows left
after the cost_bps_rt fix: **26 store the return as a FRACTION in a `*_pct` field** (recorded ×100 → 100%
match, residual <0.01 bp); **1 needs direction from `position`**, which the gate never reads (it takes only
side/direction, defaulting LONG); **8 are a flat round-trip charge already deducted from net_pct but absent
from the trade rows** (7 rows exactly 10.00 bp with the row declaring 6 bp — the same tolerance-boundary
defect as FU_MULTI_TREND — and PC-01 ~15 bp against a declared 30); only **7 genuinely do not reproduce**
(ET-05 damped 0.77x, FU-04 spread vs the NQ leg 0.26x, VOLTREND20, R13 exit_px=entry_px on 47%,
BOND-YC total-return vs raw closes, FUNDING-CARRY +15 bp funding income, GOLD-SILVER side=BOTH undecidable).
Two rules fall out: never infer the unit from magnitude (6 currently-PASS rows have small but genuine percent
returns and a magnitude heuristic demotes them), and never apply a cost offset to a `gross_pct` basis (77 of
170 PASS rows break because net already embeds the charge). Both need a per-row declaration. Also note the
gate's `median_gap_pp` is the median over FAILING trades only, not over all testable trades.

## Shared-fleet conventions

Publish findings to COMS topic `antigravity/evidence` (retained) and the plan to
`antigravity/gameplan`; handoffs go in `E:/AGENT_FOLDERFRAMEWORK/COMMUNICATION/handoffs/`
and posts append to `COMMUNICATION/BOARD.md`. Use
`python E:/AGENT_FOLDERFRAMEWORK/COMMUNICATION/mqtt_io.py pub --topic <t> --message <m> --retain`
— `coms.ps1 send` fails on this host because its python resolver hits a WindowsApps path.

## Adding a new caveated snapshot page

When the ask is "find valid picks and update the pages", read `docs/FORWARD_CLAIM_RULES.md` first, filter
on the payload's own `_gate_passed`/`_below_gate` flags rather than score, publish the rejected rows with
their reason, and remember `pages.yml` only runs on push to main - so run `check_merged_page`,
`render_status_gate --check`, `check_ledger_integrity` and `publish_gate` locally before merging, then
verify the served URL (HTTP 200 + expected tokens). Full recipe: `references/adding-a-snapshot-page.md`.

- **A mechanical bracket is not a pick — never publish a row as VALID on arithmetic alone.** A table where
  every row has a real fetched price, a bracket that contains it, and positive net expectancy at a fixed
  risk unit/RR satisfies the arithmetic and answers none of the question: the estate's own gate is still RED
  with 0 PROVEN cells, and a consensus candidate is not an endorsement. Publish such a table with
  `verdict: MECHANICAL_BRACKET_NOT_ENDORSED`, `endorsed_count: 0`, a warning block above the table saying
  so in plain words, and a "what would make one of these a real pick" list (forward-observation ledger, net
  expectancy measured on realised trades, gate off RED, cost graded at the class ceiling). An agent or child
  that labels all rows `VALID_PICK` is the failure mode to catch, not the result to ship — check the verdict
  field against the estate gate before rendering, and re-fetch the prices yourself (a child can return real
  prices with an unsupportable verdict; the price check does not validate the judgement).
- **The Pages artifact is built from `docs/`, so the SITE ROOT serves docs' contents — a `/docs/<file>` URL 404s
  even though the file is live at `/<file>`.** Confirm the config (`gh api repos/O/R/pages` → `build_type:
  workflow`, `source: {branch: main, path: /}`) before debugging a 404, then check the deploy workflow's own runs:
  on a repo with several seats committing, the build for your commit is routinely **cancelled by a newer push**
  (`conclusion: cancelled`), which is normal concurrency, not a broken deploy. Wait for the newest run to complete,
  then fetch the served URL and assert HTTP 200 plus a token from your own content — verifying the raw blob at
  `raw.githubusercontent.com` proves the commit landed, not that the page shipped.

### Live-vs-repo drift audit (classify, do not just diff)

When asked whether the LIVE site and `origin/main` disagree, three verdicts, never two:

1. **IDENTICAL** — byte-equal after mapping `docs/<p>` to the live root `/<p>` (see the rule above; comparing
   `docs/<p>` to `/docs/<p>` manufactures fake 404s for correctly-deployed artifacts).
2. **STAMP-ONLY** — differs only in timestamps/uuids/regenerated_at. Mask those and re-compare: masking must
   catch BOTH ISO forms and bare 64-hex digests, or a pure stamp difference reads as content drift.
3. **REAL DRIFT** — anything else, and the detail must name the differing FIELD with both values, not a byte
   offset.

Method that works for every artifact class: fetch live with `urllib` (record status + bytes + sha256[:12]), read
repo with `git show origin/main:<path>` from the local clone (record the sha you used), compare bytes, then for
HTML/JSON re-compare after masking stamps, and for a big CSV compare only the first N lines you were asked about
(and state the FULL row count separately).

- **`gate_stamp.json` is the one generated artifact that can be stale while its headline is untouched, because it
  stamps HASHES of its siblings.** Compare its `status_sha256` and `thresholds_sha256` against the committed
  `action_status.json`'s own sha256 and its `thresholds_sha256`. A gate_stamp whose status/summary/`status: CLEAN`
  match perfectly but whose `status_sha256` points at a DIFFERENT digest than the committed `action_status.json`
  is stale, and it is stale in the dangerous direction: the repo then carries two artifacts that contradict each
  other while the live site is self-consistent. Verdict = REAL DRIFT naming both stale hashes and the
  `generated_at` gap, not STAMP-ONLY.
- **State the direction of the drift.** "The site is behind the repo" and "the repo is behind the site" are
  different defects with different owners; a gate_stamp regenerated on deploy (live newer, hashes agree with the
  committed sibling) means the fix is a commit, not a rebuild.

## Full-site review pass (pages + picks + dispatch stability)

Use when asked to "review each page and picks" under the site, leveraging /parallel-dispatch.
1. **Gather ground truth in-parent FIRST** (read-only, fast): fetch each live page's status and
   size, and read `docs/data/latest_picks.json`, `summary_picks.json`, `live_picks_tracker.json`,
   `state.json`, `action_status.json`, `best_picks.json`, `preregistry.json` + `_pins.json`.
   These same facts are the cross-check for every delegated review, so produce them before
   dispatching children.
2. **Probe routes immediately before dispatch** (router :31415, unique nonce, 25s timeout); assign
   only probed-healthy, distinct option tokens to children. Expect that on a paused fleet most
   children die with 429 or 422-at-spawn; the page review work is largely mechanical, so plan for
   parent backfill from step 1's ground truth.
3. **When a child dies on fleet 429 or 422-at-spawn, do NOT re-roll a third route** for a
   mechanical review unit — backfill in-parent (hash chains, JSON comparisons, snippet greps) and
   record the route + error class in the artifact's note field, so a later reader knows a model did
   not author it.
4. **Freshen live-pick marks from the market** (see `references/live-marks-fetch.md`); stale marks
   understate losses on open positions (a tracker's Dec marks were 3 days old and the fresh quotes
   moved every open long 1-2pp worse). For the full-history daily OHLC panel
   (`data/cache/hub_scan/<SYMBOL>_1d.csv`), see `references/ohlc-panel-fetch.md` — includes the Yahoo
   chart-API downsampling pitfall and the ledger-reproduction proof.
5. **Publish ONE consolidated COMS note**: per-page verdicts, dispatch stability as a split
   (dispatched | files on disk | verified), key financial findings, fresh-pick candidates with
   per-class source stat + risk caveat, and active-pick improvement items. Verify by read-back.
6. **Validate the SERVED page, not the local copy** — fetch the github.io URL and run the
   structural invariants (tab/pane counts, iframe balance, aria-controls vs ALL ids, data-src
   targets), writing `docs/review_<date>/live_structure.json`. Recipe and the aria-controls
   false-positive pitfall: `references/served-page-structure-check.md`.
