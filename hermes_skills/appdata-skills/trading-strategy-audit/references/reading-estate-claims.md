# Reading a strategy estate's own claims

Most of the work in auditing a matured trading repo is deciding which of its own documents to
believe for five minutes. Do this before writing any analysis, or you will audit a number that was
already retracted.

## Order of trust

1. **Machine-written per-class ledgers** (`*_verdict.json`, `*_truth_by_class.json`, intrabar-resolved
   sidecars). These carry `generated_at`; check it is fresh before quoting anything.
2. **Pre-registered condition sidecars** (e.g. an `entry_conditions_forward.json`) — the cheapest
   source of testable hypotheses in the whole repo, because each condition already ships with its
   own honest `n`.
3. Nothing else. README status lines, master plans and 90-day plans are *intent documents*: they
   carry snapshot numbers that go stale within days and have shipped self-contradictions (one bond
   class quoted at PF 0.66 and 1.72 in the same estate on the same day). Never quote a plan's
   PF/WR/n as current.

## The four traps that make an estate look better than it is

- **Duplicated checkouts.** A repo with ~350 worktree copies of the same skill can hold divergent
  numbers for the same class and period, so two auditors disagree while both citing "the repo".
  Read the `origin/main` version (or the newest artefact by mtime), and record the exact path plus
  `generated_at` you actually read.
- **Two definitions of n.** Raw `closed` runs 1.5-3x the verdict-grade count (wins+losses after the
  validity filter). When two reports disagree by that factor, check the n definition before
  investigating the strategy.
- **Resolver artifacts masquerading as edge.** A high win rate on rows that mostly exited by TIME
  with `pnl = 0` is a resolver that gave up, not a strategy (one class had 72.5% of picks time-exit
  at zero). Same signature: one strategy showing 76.9% WR / PF 11.6 while the class sits at PF 0.36
  — it will already have been retired as an artifact.
- **Self-declared "proven"/"ultimate" strategy docs.** AI-authored skills in these repos sometimes
  admit in the small print that their numbers are synthetic, and the estate's do-not-relitigate
  list then names them. Read that list FIRST; it is binding, and re-reporting its entries as fresh
  candidates wastes the whole audit.

## Locating the deficit

When a class fails, the useful output is *where* it fails, not that it fails. Two cheap separations:

- Same entry, better exit → if the production emitter mix gives PF 0.2 while a clean lab on the same
  asset gives PF ~1.9 with conditioned entries and honest costs, the deficit is entry selection (or
  resolution), not exit geometry. Say which one the evidence supports.
- Long vs short leg → report separately. An edge carrying net PF 1.38 long and 0.87 short on identical
  entries means the short side is the loss centre, and averaging hides it.

## Writing it up

- Every claim labelled `(asset_class | n | timeframe)`, plus the source path and `generated_at`.
- Name the classes you could not test and why (no bars, no data, naming mismatch) rather than
  omitting them — an absent row reads as a pass.
- Before quoting a sidecar condition as tested, verify its definition is reproducible on your data.
  A condition gated on session or 1h bars cannot be tested on daily closes; calling that "tested" is
  a false claim, so label it a daily analogue and state what was dropped.
