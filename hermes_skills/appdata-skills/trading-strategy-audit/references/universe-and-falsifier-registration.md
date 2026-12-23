# Registering a forward test: universe, falsifiers, and what "blocked" means

A registration is a promise about future data. Three things make it testable; omitting any one of them produces a
forward record that cannot be judged.

## 1. Define the universe, or the test has no subject

"Equity universe", "liquid majors", "top-20 momentum names" are not universes. A registration must enumerate:

- **the tickers**, as a list, not a description;
- **the admission rule** (listing venue, minimum history, ETF vs single name, no leverage);
- **point-in-time behaviour** — which pinned panel vintage is the universe of record, and what happens to a symbol that
  lacks lookback history in a given month (drop it for that month and record the drop);
- **survivorship**, stated explicitly. A panel fetched today from live listings excludes delisted names; that bias is
  usually small for ETFs and material for single names, and either way it must be written down rather than discovered
  later.

When the forward test has to run on a different set than the in-sample work (the panel has 12 ETFs, the research used
single names), the entries must say so — a `scope: PROXY_*` label on every computed row plus one sentence in the
registration: *a forward pass on the proxy corroborates the rule family, not the original universe-specific claim.*
Never let the substitution be implicit.

**One source of truth.** The writer reads the ticker list from the registration and refuses to run if it is absent. A
second hardcoded copy in code is the defect, not a convenience.

## 2. Every falsifier needs a clearing clause and a failing consequence

A falsifier that only says "t < 2.0 fails" cannot be enforced once it has already fired: the candidate sits blocked
forever, or someone argues it past. Record, per falsifier:

- **sample** — which trades, and whether a derived quantity (e.g. the largest contributing symbol) is recomputed from
the forward record rather than inherited from the holdout;
- **statistic** and **threshold**, with the cost floor stated in the same units;
- **windows** — e.g. the full record *and* the most recent N non-overlapping trades, so one good stretch cannot carry it;
- **minimum n before evaluation** — below it, issue no verdict at all (distinct exit code, message explaining why);
- **consequence of failing** — WITHDRAWN (permanent) vs stays BLOCKED (while unevaluable). These are different states and
  the registration must pick one per falsifier.

## 3. Make the gate two-way

A promotion gate must be an executable rule, not prose:

- while any registered falsifier is triggered and **uncleared**, the gate cannot be OPEN and capital must be 0;
- a falsifier counts as cleared only with evidence carrying the statistic, the n, and `reproduced: true` from a second
  implementation;
- refuse a clearing plan that omits any required field — two readers could not compute the same pass/fail from it.

Test all four directions, not just the block: open + uncleared → fail; open + cleared-with-evidence → pass (proves it is
not a permanent veto); open + unreproduced evidence → fail; incomplete clearing plan → fail naming the missing field.

## Two robustness checks worth registering on every momentum-style candidate

- **One-name dependency.** Remove the single largest contributing symbol from the holdout and recompute; if the
  statistic collapses (a holdout t of 3.19 falling to 1.86 on 25 trades), the "edge" is one name's run. Register the
  symbol-drop as a falsifier; when it has already fired on the holdout, say so in the registration rather than waiting
  for the forward record.
- **Cost convention.** Round trip vs per leg changes the statistic materially (12 bps round trip gave t 2.26/3.19;
  24 bps gave 2.18/3.12). State which convention the registration means, then report the candidate at both — a
  candidate that survives double the declared cost is a stronger result, and the gap explains any disagreement with a
  replicator that charged per leg.

## Replication is part of the registration, not a courtesy

Three implementations agreeing on n and pass/fail, with t inside a rounding band and every difference explained (rule
variant, cost convention, split boundary), is the standard. A disagreement waved off as "rounding" is where a silent
definition change hides: the non-overlap rule alone moved one strategy's holdout t from 1.00 to 0.22, and a different
split date with identical n showed the boundary fell where no trade sat. Write the definitions down before the numbers,
and when a replicator disagrees, find the mechanism before deciding who is right.

## The forward record needs a producer

A registration whose data file does not exist, or which is written by an agent-prompt job rather than a script, cannot
be evaluated — an LLM job that silently does nothing leaves exactly the same artefacts as a strategy with no trades.
Record file, script writer and cadence together; a checker should fail when the file is missing, the writer is not
scheduled, or the file is older than twice the cadence. Where the writer cannot exist yet, allowlist it with a date and
a reason, and make the entry expire.
