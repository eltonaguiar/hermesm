# Scoping triggers, measuring frequency, and designing ratchets

Depth for the questions: *which trigger costs what*, *can frequency be reduced*, and *how do I add a gate that
cannot silently pass*.

## Measure the trigger split before proposing a frequency cut

Pull `/repos/O/R/actions/runs?created=>=<24h ago>&per_page=100` and page it, then bucket by `event`.

- Schedule is often **less than half** the wall-clock. On a busy repo the commit-driven legs (`push` + `pull_request`)
  can equal or exceed `schedule`, and they are invisible if you only read `on: schedule:` lines.
- Stop at the page cap and say so: "at least N runs" — never report the fetched count as the total.
- Attribute minutes as `updated_at - run_started_at`; bucket by `(workflow name, event)` before naming the top consumers.
- The largest single line is frequently one workflow on `pull_request` (a test suite), not any cron.

## Screen `paths:` filters with real glob semantics

A filter that matches nothing is a trigger that can never fire.

- `fnmatch` has **no** `**` semantics: `a/**/*.py` requires a literal `**` segment there and matches nothing. Compile
  your own matcher — `**/` -> `(?:.*/)?`, `**` -> `.*`, `*` -> `[^/]*`, `?` -> `[^/]`, escape the rest.
- `!pattern` is an exclude, never a path. Skip negations; counting them as unmatched globs is pure noise.
- Read the file list from `origin/main` (fetch it, or the contents API), **never a working tree**. A stale clone produces
  false "missing file" findings that look exactly like the real defect.
- A filter naming a **gitignored** artifact can never match: a push diff only contains tracked files. Confirm with
  `.gitignore` + a contents-API 404 before believing the trigger exists.
- Screen `paths-ignore:` as well as `paths:`, and every trigger, not just `push`.

## A duplication is not automatically waste

Before deleting the second invocation of a check, read the workflow's own comment above the trigger.

- The same guard on both `push` and `pull_request` with identical `paths` runs twice per PR. That is measurable
  (count push runs by `head_branch`: main vs the rest) and it is cheap to "fix" by scoping push to `main`.
- But a wide `push.branches: ['**']` may be a **deliberate** widening to cover side branches, and a comment in the file
  will say why (e.g. it was narrowed from an allow-list of prefixes that could not cover every `fix/*` and `claude/*`
  branch). Scoping it back silently removes coverage that was added to catch a specific class of failure.
- The cheaper direction, when the owner wants the runs back, is usually the opposite: keep the wide push leg and drop the
  `pull_request` leg, because a same-repo PR already shows the branch-push checks. State the cost: fork PRs never fire
  `push`, so that trade breaks for forks.
- Report the measurement, name the trade, and leave the decision to the owner. Do not ship a frequency cut that removes
  coverage unless the file is silent about intent.

## Ratchet gates: new findings always fail; the allowlist is what ratchets

When a check finds N pre-existing problems and you do not want a permanently-red gate:

- Allowlist each known row **with a named fix** in the reason string, keyed by identity (file, kind, name).
- **Only allowlisted findings may pass.** Any finding not on the allowlist fails the gate immediately, regardless of count.
  A design where the gate passes because `len(findings) <= CEILING` lets a brand-new defect through the moment the
  allowlist and the finding count happen to line up — an accident that is easy to construct.
- Ratchet the **allowlist size**, not the finding count: it may shrink, never grow. A refusal to grow is what pins the
  fix debt.
- If reality legitimately grows the number, record the new figure with the reason in the constant's comment. "May go
down, not up" is enforced by the human step of writing that sentence, not by silently bumping the number.

**Before re-baselining a ratchet, check whether your own tool is what moved it.** A duplicates ratchet (two stored copies
of one artifact) climbed 298 → 299 → 305 inside a single day, and every bump was caused by the refresher rewriting only the
maintained copy while the legacy copy stood still — the ratchet was reporting that two copies exist, not that anyone wrote
a new one. Teaching the refresher to write **both** copies whenever both exist moved divergence 305 → 12 and stale copies
32 → 0 in one run, so the ceiling could come *down* (299 → 12) instead of up. A ratchet that needs bumping every cycle is
naming the writer, not the debt: fix the writer, and the allowance shrinks by itself.

## A new rule versus old history: ratchet the count, do not rewrite the record

A newly-added guard can be right about the rule and still fire on rows it did not create. Three responses look plausible;
two are wrong:

- **Revert the rule** — loses the gate entirely.
- **Rewrite the record so the gate passes** (delete the offending rows/files) — destroys the evidence the gate exists to
  protect. A submission log is proof of what an agent submitted; purging it to satisfy a new rule repeats the original
  silent-drop failure with extra steps.
- **Ratchet the count** — correct.

Recipe:

- keep the rule, but return its hits **separately** from hard errors (malformed structure still fails outright);
- compare the count against a committed baseline file: growth fails, equality passes and prints both numbers;
- give the tool an `--update-baseline` that rewrites the file **and adopts the new number in the same run**, otherwise the
  update exits non-zero and reads as broken;
- when the mechanism is an allowlist instead of a count, `--strict-baseline` must fail on **stale** entries, and deleting a
  fixed defect's entry is the shrink step — iterate until `0 new, 0 stale`.

Prove it in both directions or you have built decoration: current state passes, a deliberately lowered baseline fails and
names the delta, and `--update-baseline` exits 0.

Expect the second-order effect. Fixing a detector that was fabricating findings makes the entries allowlisted for those
findings **stale**, so the strict baseline starts failing until they are deleted — that is the ratchet working, and the
stale list is also a free list of defects that have since been fixed.

## Distinguish "rule right, scope wrong" from "rule wrong"

Read the flagged lines before designing a fix. A job-level `concurrency:` block under a workflow-level one is a documented
GitHub feature, not a duplicate key; a rule that counts `concurrency:` occurrences without checking indentation forbids a
legitimate pattern, and the remedy is to close the PR with the evidence — not to reformat working workflows.

The tell is in the files themselves: their own comments explain the design (`# Same concurrency key as index deploy —
serialize FTP writes`). If the only way to satisfy a rule is to delete a deliberate, documented line, the rule is wrong.
Say that, quote the line, and ask for the rule to be rescoped to what it actually means (duplicate key at the *same*
level).

## Validate a fix by its head_sha, and sample the baseline

- A run inherits its commit from when it was **queued**, not when its job started. Check `head_sha` against the merge
  time, and read the file at that SHA (`/contents/<path>?ref=<sha>`) to confirm the fix is present, before calling the run
  a validation. Queue delay on a busy repo is tens of minutes — long enough to hide a merge.
- State the prediction first. "If this fix is in this SHA, the old error must still be absent / still be present" turns a
  log read into a check you can fail.
- A baseline taken from two runs is not a baseline. A step measured at 12-17 minutes across two samples may run in one
  minute on identical code the next day; if data volume drives the cost, say "intermittent, likely volume-driven" and do
  not quote a single number as the thing a fix will cut.
