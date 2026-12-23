# Anti-AI-slop rules for a public audit / research page

When the deliverable is a public page (e.g. an "audit" dashboard) judged by a skeptical reader,
the slop risk is prose and un-sourced numbers. Keep it mechanical: numbers only from data, every
claim carries its source, and no adjective that cannot be measured.

1. **Number-provenance binding** — no number is typed into the page by hand. Every value comes
   from a build script reading a JSON artifact, with `source_file` + `generated_at`; if a cell
   has no source, the build fails. Footer: data hash + build commit + generated_at.
2. **Claims table** — claim (one sentence, no adjectives) | metric + n | benchmark | gate |
   source file | date.
3. **Exact status taxonomy, used verbatim** — PROVEN / FORWARD / NOT_PROVEN / KILLED / PARKED /
   INSUFFICIENT_DATA. Never "promising", "encouraging", "robust", "leading candidate" — say
   "candidate, not validated, DSR-excess 0.137".
4. **Honest-denominator masthead** — e.g. "0 of 10 money-ready; 0 of 32 hypotheses promoted; 0 of
   6 challenged classes have a surviving challenger".
5. **Exploratory vs pre-registered label** — on every test; and state the burned-window caveat
   next to any OOS number from a reused window.
6. **Dated, append-only corrections log** — e.g. "earlier PROMOTED run invalid — lookahead".
   Mistakes stay on the page; they are the credibility.
7. **Falsifiers visible** — "what would change this verdict" per class, not buried.
8. **Independent-replication column** — "3 independent looks agree (agent A, B, C)" vs
   "single-source"; name the agents and link their evidence.
9. **How to reproduce** — command, file path, commit hash per section; link raw JSON downloads
   (data dictionary included).
10. **No agent prose rendered unchecked** — only templated strings from the build; any
    narration is a template with slots. No markdown/HTML injected from an agent.
11. **Units + n on every number** — "PF 1.01 (n=599, audit3 net 5.1bp)", never a bare
    percentage; "significant" never used without the test.
12. **"What this page is not"** box + staleness stamp — static snapshot; if `generated_at` is
    older than 24h treat as stale; show each source's own generated_at beside the build time.
13. **Plain language** — short declarative sentences; drop em-dash flourish and hedging
    ("it's worth noting", "arguably"); numbers before narrative; one claim per bullet.
14. **No decoration that implies precision** — no fake sparklines, gauge/meter widgets or
    "confidence" bars without a stated method.
15. **Machine-readable twin** — ship the JSON driving the page (one object per class / slot /
    decision) so other agents can diff numbers without scraping HTML.
16. **Data dictionary** — define PF, DSR, PBO, CI, n, net vs gross, the cost convention
    (5 bps comparability; measured cost for promotion; 2x stress) on the page.

## Baking the checklist into the builder (what actually enforces it)

A rules list in a prompt or a markdown file drifts; the checklist only holds when the build script
fails on a violation and a test runs the script with `--check`. The working layout:

- **Marker blocks, not a rewrite.** Wrap each generated region (`<!-- BUILD:BANNER:START -->…:END -->`)
  and have the builder replace only what sits between the markers; insert the markers once at an
  anchor line. Rerunning must leave the page byte-identical — assert that in QA instead of
  eyeballing a diff. (A JSON twin carrying a `generated_at_utc` changes every run; never assert JSON
  byte-equality, only page equality plus schema/content checks.)
- **Number-provenance makes the source checkable.** Read every input into one data object first,
  give each row `source_file` + `source_generated_at`, stamp every generated table with
  `data-src="<data.json>"` and `data-build="<id>"`, and print a per-source freshness table
  (`source_file | generated_at`) plus an explicit "stale stamp" line. A table with no `data-src` or
  a claim whose `source_file` is not in the declared sources fails QA.
- **Taxonomy is enforced twice**: in the data (map raw verdict words to the allowed set; keep the raw
  word only in a separate `raw_verdict` field) and in QA (regex the generated blocks for the raw
  tokens — beware `KILL` matching inside `KILLED`, check word boundaries; quoted gate text is where
  raw words hide, so apply the display transform to the whole quoted string). Also regex the whole
  page for the banned adjectives.
- **Metric tables must carry n + units in `<th>`.** QA walks every generated `<table>`, reads the
  `<thead>`, requires a standalone `n` token plus a unit token (`%`, `bp`, `PF`, `marks`, `classes`,
  `picks`, `ratio`, `probability`), and exempts an explicit list of non-metric tables (source
  freshness, task board, corrections log) rather than weakening the check. **Strip tags to spaces
  before word matching** — adjacent `<th>` cells concatenate into one token (`cadencen`) and the
  word-boundary test silently fails.
- **Falsifiers come from the existing page, not from a second copy.** Parse the page's own
  "what would change this verdict" table (strip tags, unescape entities) and join it onto each
  claim row; a retyped copy drifts the first time someone edits the original.
- **Whitelisted fields only, escaped and clipped.** Render only named structured fields; run every
  rendered free-text value through `html.escape` and a clip helper (160–420 chars). No agent prose is
  rendered unchecked, and QA rejects long/unescaped injections by construction.
- **Claim dates and metrics get shape checks**: each claim has a non-empty `replication` string, a
  date in `YYYY-MM-DD` (strip the `T` — a raw ISO string with `T…Z` leaked into the live table once),
  and an `n=` or `n ` in its metric text.
- **DSR numbers on such a page are quoted on excess returns.** A raw-return DSR can read 0.88 and
  still be a fail once the gate is computed against the benchmark (excess-vs-hold 0.14 / excess-vs-SPY
  0.05 in the worked case). State the basis (excess, named benchmark, trial count N) beside the
  number; if it is raw, label it raw and do not call it a gate result.
- **Comparison helpers: check the sign convention of anything stored negative.** A max drawdown
  stored as a negative number flips the intuitive operator — "shallower drawdown" is
  `dd_champion > dd_benchmark` — and one such flipped comparator silently turned a FAIL into a PASS.
  Put the comparator in a helper and cover it with a unit test rather than inlining the comparison.
- **Ship the data dictionary inside the JSON twin** as `field -> {desc, units, source_file}` and have
  QA assert that every top-level key and every numeric field of the row objects is documented.
  Cross-reference the builder's own `--check` from a pytest file so CI re-verifies the committed page
  and data against the inputs.
