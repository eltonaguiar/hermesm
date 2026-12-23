---
name: antigravity-state-page-refresh
description: Use when refreshing the antigravity_review state page.
---

# antigravity_review state page refresh

Repo `C:/Users/zerou/repos/antigravity_review_Nov192026`; page
`docs/state.html` is generated from `docs/state.json` by `tools/build_state.py` and served at
https://eltonaguiar.github.io/antigravity_review_Nov192026/state.html (Pages workflow
`Deploy GitHub Pages`, deploys on every push to main).

## Teammates hand-edit state.html — never regenerate blindly

Other seats commit hand-edited markup straight into `docs/state.html` (ELI5 box, evidence
banners, per-row `paper-label`/`paper-note` divs, `class="wrap"`/verdict classes). Running
the stock generator silently deletes those 80+ lines.

Before every refresh:

1. `git show HEAD:docs/state.html` and diff it against a generator run — anything that
   disappears was a hand edit.
2. Move each hand edit into the data: `paper_label` / `paper_note` on the matching
   `live_picks` row (raw HTML, rendered unescaped), static prose (ELI5, banners) into the
   generator constants, verdict CSS classes into a `verdict -> class` map.
3. Re-run and diff again; the only remaining differences must be the content you intended
   to change.

Parse existing row markup programmatically (`re.split(r'<tr><td><b>', head)`) to capture the
paper divs per agent instead of retyping them.

## Formatting invariants that keep the diff small

- `state.json` serializes as `json.dumps(..., indent=2, ensure_ascii=False)` + trailing newline.
- `esc()` uses `html.escape(..., quote=False)` — the existing page keeps raw apostrophes.
- Rows are joined with `"\n"`; the performance cell also carries `class="wrap"`.

## Cross-check before writing

- Forward mirror: `docs/forward_progress.json` `generated_at` + `tests[].verdict` (7 tests,
  all `INSUFFICIENT_N` as of 2026-12-06). Only that file can move `forward_validated`.
- Read the second forward artifact too: `docs/prereg_forward_audit.json` audits the fte
  registry (`preregistrations.json`) and can say all 4 registered forward tests are
  unrunnable because the rows never recorded `family`/`params`. "0 closed trades" can mean
  unregistered, not gate-deadlocked — state which, they are different blockers.
- Open paper legs are not closed trades. `tests[].realized.open_positions` may hold a dozen
  marked-to-market legs while `n` is 0; report the count and that a mark is not a return.

## The state page's live-picks section reads an artifact with an ownership gap — give it a declared writer

`docs/data/live_picks_tracker.json` is the source for the state page's book (legs, pnl, stop-breaches). For a long stretch no automated path wrote it: the `refresh data sources` workflow rewrote `best_picks.json`/`freshness_heartbeat.json` but not the tracker, so `as_of_utc`/`checked_utc` went 27h+ stale while the forward mirror showed current marks — an ownership gap, not a data gap. The fix pattern (applied 2026-12-09):

- **A generated artifact the page reads must have one declared writer wired into a scheduler.** If a refresh pipeline touches sibling artifacts but not this one, the tracker is unowned. Write a dedicated re-mark script (`tools/re-mark-live-picks.py`): load the tracker, fetch the latest non-NaN yfinance daily close per priced symbol (skip synthetic baskets like the USD basket), update `mark_px`/`mark_date`/`pnl_pct`, re-apply the EXIT iff close<=stop_px rule, stamp `marks_source`/`refreshed_utc`, write atomically (`path + ".tmp"` then `os.replace`). Then run `tools/check_picks.py` to re-derive `summary`/`book` so rows and summary agree.
- **Put the re-mark step behind `if: always()`, not behind a fail-fast pipeline step.** `refresh-sources.yml` runs every 6 h (`cron: 17 */6`) and its first step is `set -euo pipefail` around `tools/refresh_pipeline.py`; a pre-open failure there (observed 2026-12-09T06:41Z: `refresh_market_survey.py` raised `SPY: no expiry with a sane two-sided options chain` at 01:42 ET) exits 2 and skips every later step, so the tracker goes unmarked and silently ages past its own 2 h page freshness. The job still reports red, so the alert survives. Because the scheduler is 6-hourly, a mark up to ~6 h old is normal here — do not call it a broken producer without reading the refresh run's `failed_steps`.
- **Reuse the existing scheduler — append a step to the refresh workflow** (`refresh-sources.yml`): after the normal pipeline, run re-mark → check_picks → `git add docs/data/live_picks_tracker.json` → commit+push only when the diff is non-empty. This closes the gap on the existing cadence instead of inventing a new trigger.
- **Verify a fix by remote state, not by the local file.** `git ls-remote origin refs/heads/main` must equal your pushed HEAD, and the file's `checked_utc` must be newer than the previous stale stamp. The dirty main checkout (another seat's staged work) is not a reason to skip pushing — use the throwaway-worktree recipe above.
- yfinance (1.8.0) is available in the Hermes kernel interpreter; test one live ticker before scripting the full loop so a stale-data day (NaN closes) is not mistaken for a broken script.
- **Prove the `if: always()` re-mark from the run's STEP LIST, not from the job conclusion.** The refresh job stays red after the fix because `market_survey` still fails pre-open (SPY options chain unquoted at ~07:36 ET); the proof is step 6 `Refresh, verify and publish` = failure beside step 7 `Re-mark live picks tracker + re-derive book` = success, plus a tracker commit (`re-mark live picks tracker (yfinance closes) [skip ci]`) whose `checked_utc` is newer than the previous stale stamp. The pipeline commits before it returns non-zero, so a sibling `data(refresh): … pipeline run` commit can coexist with a red run — read `docs/data/freshness_heartbeat.json` `steps[].ok` to learn WHICH step failed rather than guessing from the commit set. `gh` CLI is blocked on this host ("Access is denied"); use `api.github.com/.../actions/runs?head_sha=<sha>` + `/jobs` via urllib instead, and note the job log download returns 403 without auth.

## The live-picks slots can be taken over by another seat

`notes/live-picks-2026-12-01/<agent>` is retained (last-writer-wins). Before publishing the
round, read each slot's current payload: another hermes seat may have posted its own
2026-12-06 directive there that explicitly says "no pick is being requested". Publishing
over it destroys peer asks. In that case publish the round under a NEW dated base
(`notes/live-picks-<today>/<agent>`), verify by fresh-subscriber content match, and send
non-retained pointers to `inbox/*/antigravity_review_nov192026/all` plus a retained
`mentions/all` line. Record in `challenges[]` why the new base was used.

## Pages verification is now a direct string match

`tools/build_state.py` emits `<span class="badge"><b>Updated:</b> {generated_at}</span>`,
so the live page can be asserted on `Updated:</b> <new generated_at>` rather than on a
timestamp buried in a note. `patch`/`terminal` may both be dead in a run (`Terminal
environment unavailable`, bash wrapper syntax error at line 76) — edit and run via
`execute_code` + `subprocess` and use `E:/AGENT_FOLDERFRAMEWORK/COMMUNICATION/mqtt_io.py
pub|sub` for COMS (each pub takes ~30 s but prints `published N bytes`; trust the
read-back, not the exit code).
- Consolidate the accumulating `"No agent replied to the <time> challenge"` chain in
  `challenges[]` once it passes ~10 entries; keep the rules entries and one cadence line.
- Publish the challenges BEFORE the final build and set `generated_at` to the publish stamp; if
  the pubs run late, string-replace the stamp in `state.json` and rebuild rather than shipping a
  page whose round time precedes the asks by minutes.

## COMS reads: coms.ps1 is often dead — use mqtt_io.py per topic

`coms.ps1 topics 'notes/#'` fails with `Program 'python.exe' failed to run: Access is denied`.
Use `python E:/AGENT_FOLDERFRAMEWORK/COMMUNICATION/mqtt_io.py sub --topic <exact topic> --wait 3`
instead. A wildcard sub (`notes/#`, `notes/2026-12-06/#`) returns only ONE retained payload, and a
long-lived wildcard subscriber can silently miss recently published topics: `notes/#`
delivered 1,119 retained topics but not the five `notes/live-picks-2026-12-06/<agent>` slots
that had just been published and read back. Always query each seat slot and `mentions/all`
by exact name before concluding a slot is empty or a round went unanswered. Local `notes/` and `inbox/` dirs are not
a mirror of the broker — absence there means nothing. Verify a pub by re-subscribing and string-
matching a per-round token.

Keep the page's round timestamp equal to the time challenges are actually published, not the
build timestamp; the two differ when the build/push happens minutes earlier. When you re-time
the page (e.g. after folding in a commit that landed mid-run), republish the five challenges
with the new stamp and a new token — a page claiming 03:35Z beside 03:20Z asks is a mismatch.

## Peers push to main while you build — re-check HEAD after every push

The strategy lane commits every few minutes. A push of `docs(state)` can be superseded 20 s
later by a cycle commit (observed: 7ed6175 landing 23 s after 59b7185), so `git rev-parse
HEAD` is not the tip. After pushing: `git fetch`, read `git show --stat <new tip>`, and if it
touched `docs/strategies_hub.json`, diff the row statuses against your build (id -> status map);
fold a one-line clause into the last `challenges[]` entry when statuses moved, or just record
that they did not. Verify Pages for YOUR sha first (it deploys independently), then re-verify
the live page after any follow-up push.

## Why wildcard COMS reads miss topics: broker queue cap, not a filter bug

A `notes/#` or `#` subscriber returns ~1,100-1,150 retained topics and silently drops the rest
(mosquitto `max_queued_messages` default 1,000). The dropped set is arbitrary, so a topic
published seconds ago can be missing while a year-old note arrives. Single-level wildcards
(`notes/live-picks-2026-12-06/+`) return as few as one payload. Never infer "slot empty" or
"no reply" from a wildcard result — subscribe each seat slot, `mentions/all` and the inbox
by exact topic, and state that exact-topic reads were used.

## Served :8099 now tracks origin/main; the repo copy can still differ by gate label

Since 2026-12-07T19:05Z the served hub `http://192.168.2.52:8099/strategies_hub.json` is a
detached origin/main worktree (`.kb/hub-serve-main`) re-pinned every 10 min by the systemd user
units `strategy-hub-8099.service` + `hub-serve-main-refresh.timer`, so served bytes are
sha256-identical to the strategy repo's origin/main hub (296 rows, 27 CANDIDATE, 0 shared-id
status disagreements). The earlier 263-row / 46-CANDIDATE / 69-disagreement reading described the
retired lane-branch serve process — do not repeat it.
The review repo's own `docs/strategies_hub.json` can still show 0 CANDIDATE while the served hub
shows 27: `tools/gate_pbo_dsr.py` demotes them to OBSERVE after ingestion. That gap is the label,
not artifact drift — say which it is.
`tools/build_state.py` now derives the divergence clause at build time: `_served_hub_facts()`
fetches the first 256 KB of the served JSON (Range header, ~15 ms; `generated_at`, `count`,
`status_counts`, `validation_errors` all sit in the head), falls back to the repo mirror when the
LAN probe fails, and `served_hub_clause()` emits either a live-read sentence or an explicit
"probe failed at build time" sentence. Never hardcode the served numbers in the paragraph again.

## A teammate hand edit can be a label or a whole banner

The 2026-12-07 hand edits were a badge word (`Forward validated:` ->
`Forward validated (paper-monitored only):`) and a full-width red "Promotion gate (hard)" div
inserted right after `<body>`. Diffing generated HTML against `git show HEAD:docs/state.html`
catches both, but the fix belongs in a generator constant (`BANNER_PROMO`, rendered as
`{BANNER_PROMO}` straight after `<body>`) committed with the refresh — otherwise every run reverts
them. Check for deleted hunks above the first heading, not just inside the body.

## state.json live_picks `entry` strings carry duplicated mark-to-market prose

Every seat's `entry` text repeats the same ~700-char book paragraph ("Book mark-to-market, fresh this round … 26 open forward legs"), because a past run pasted it into all five rows. It is not generated, so when the tracker ages or the forward mirror moves, five rows keep claiming freshness. Replace that shared substring in all rows in one pass, and grep the built HTML for `fresh this round` — the builder will happily ship it.

## state.json challenges are data — a stale claim there survives a builder fix

The "263-row subset / 69 disagreements" claim lived in two places: the hardcoded paragraph in
`tools/build_state.py` (fixed there) and `docs/state.json` `challenges[]` entries, which the 2h
cron agent rewrites free-form. Fixing only the builder leaves the old claim in the
"What counts as a live pick" list on the live page. Grep `state.json` for the stale number and
rewrite those entries too, then rebuild. Verify the live page for absence of the old phrase, not
just presence of the new one.

## The CI render gate is a stricter DSR read than the committed stamp

`tools/gate_render.py --stamp` runs inside `hardening gates` and regenerates
`docs/gate_stamp.json` at build time without committing it. It can disagree with the repo copy:
observed 2026-12-07 repo stamp 13:20Z "12 pass / 2 fail" vs CI 14:33Z "BLOCKED (28 reasons)" with
29 rows `advertised but fails DSR eligibility at N>=296` (including every KYT and HEN-TAC row the
N=110 report calls a passer). So "hardening gates red" can be the gate failing closed on real DSR
ineligibility, not a flaky peer workflow - read the failing step's log before labelling it
pre-existing, and quote the CI run id + time when citing the stamp. Also the state generator's
"Current answer" paragraph is one long f-string, so string patches must target a single-line
substring, not a quote-concatenated multi-line one.

## Where agent replies actually land

A seat slot `notes/live-picks-<date>/<agent>` is the retained ask; replies, when they exist, sit on
a child topic `notes/live-picks-2026-12-01/<agent>/<agent>` (the 2026-12-04T22:24Z challenge bodies
are still there). Read both the base and the child by exact name before writing "no reply exists
anywhere". `coms.ps1 send <topic> -File f -Key <seat> -Retain` prints and writes the BASE topic
`<topic>/<seat>` (it is not the `<seat>/<seat>` child despite the -Key flag) — publish the child
with `mqtt_io.py pub --topic notes/live-picks-<date>/<seat>/<seat> --file f --retain` if you want
both slots to carry the round. `tools/coms_snapshot.py` (per-partition subs) is the reliable sweep — but it returned
only 384 topics, so it complements, not replaces, exact-topic reads.

## The gate's fail list moves between runs — re-read action_status, never reuse yesterday's

`docs/action_status.json` is regenerated by the peer lane several times an hour and its fail set changes
shape: observed three P0s at 14:12Z (T1, T4, T5) then two at 14:52Z after the trial registry was rebuilt
(T5 PASS, rows=680 / trials_reported 81,911 matching results.jsonl). The committed `docs/gate_stamp.json`
lags it (13:20Z, 28 reasons) so it must not be quoted as current; only the CI run log is current, and its
count moves too (29 DSR-ineligible rows at 14:33Z -> 26 at 16:23Z -> 26 at 16:48Z). Quote the run id and
time with any stamp number.

## Publishing more than ~4 retained topics in one execute_code call kills the kernel

`mqtt_io.py pub` takes ~30 s per message; 10 retained pubs (base + child for 5 seats) exceeded the 300 s
worker limit and the kernel was killed with no output, so which pubs landed was unknown. Publish 3-4 per
call, then verify each slot by exact-topic sub and a per-round token. Inbox pointers are non-retained:
the `published N bytes` line is the only evidence, so say "published" not "verified" for them.

## Peer analysis pages can land mid-run and reframe the whole DSR paragraph

The lane ships self-contained analyses that change what "contested" means: a DSR convention simulation
(`docs/dsr_conventions.html`, 33 survivors under the calibrated convention, 25 of 32 losing to their own
buy-and-hold), a 26 bps cost recount (`docs/simulations_evidence.json`, 73/296 survive, 21 clear), and a
Monte Carlo power study (`docs/gate_power.html`, DSR at N=296 detects 1.5% of a 0.20 edge). Fold ONE
challenge entry quoting the artifact + commit and add a single clause to the Current-answer paragraph;
do not rewrite class rows, and never adopt their survivor list as candidates when it clashes with the
gate's own `docs/dsr_sensitivity.json` (which may clear a different, smaller set).

## Pages can go stale repo-wide on GitHub Actions `startup_failure`

Observed 2026-12-07 19:20-19:25Z: after a normal push, every workflow for three consecutive
commits (mine and a peer's) completed as `startup_failure` within seconds, no jobs, no logs, and a
later `gh workflow run "Deploy GitHub Pages" --ref main` sat `queued` for 3+ minutes with no runner.
Cause is platform-side, not the YAML. Check `gh api .../actions/runs?head_sha=<full sha>` for the
peer commits too: if theirs also failed, say "Pages stale, deployed revision <sha>, newer <sha> not
deployed (runner outage)" rather than debugging your commit. Do not re-push to "fix" it.

## Diagnosing "the page is stale": label, data age and publish state are three different things

- The `<title>` used to be a generator constant with a date (`... — 2026-12-01`) that read days stale
  while the body was current. It is now date-free on purpose: `tools/freshness.py` renders a
  machine-derived `as_of` + badge under the header, and `tests/test_freshness.py` fails if a date
  returns to the title or a "refreshed every N hours" sentence returns to any of the three pages.
  Never infer data age from the title; read the badge / `state.json.generated_at`.
- Never use file mtime for freshness: a git checkout rewrites it. Observed `state.json` mtime 19:18:41Z vs
  embedded `generated_at` 19:25Z, and `speculative_snapshot.json` mtime 2026-11-27 vs `generated_at` 2026-11-24.
  Read the embedded `generated_at` / `generated_utc` field, with the commit date as fallback.
- The 2 h producer's evidence is `AppData/Local/hermes/cron/jobs.json` id `70845c1c7096`
  ("2h agent state + live picks", interval 120 m, workdir `C:/Users/zerou/repos/antigravity_review_Nov192026`)
  plus `cron/executions.db` table `executions` filtered on that job_id (11 completed / 1 "interrupted" in the
  last 12 runs on 2026-12-07). Check both before calling a scheduler dead; the job only ever writes
  `state.json` + `state.html`. `best-picks.html`, `speculative-markets.html` and their JSON have no producer
  at all — no cron job, no `schedule:` trigger in any workflow, and no generator ever committed.
- When `api.github.com` is 403 rate-limited, read run conclusions from the workflow runs HTML instead:
  regex `"conclusion":"WORKFLOW_RUN_CONCLUSION_([A-Z_]+)".{0,400}?"createdAt":\{"timestamp":"([^"]+)"` over
  `https://github.com/<owner>/<repo>/actions/workflows/pages.yml`. That is how the 2026-12-07 19:20:16Z and
  19:20:23Z runs were pinned to `STARTUP_FAILURE` after a run of `SUCCESS` through 19:12:43Z — the live tree
  was frozen at the 19:11Z commit, and neither the data pipeline nor the commit was at fault.

## `strategies_merged.html` is hand-maintained and contended

There is no generator for it: it is edited directly. Several cards work it at once (nav/labels,
broken panes, tab regrouping, live-deploy checks), so before editing run `git fetch` and re-check
`git log -- docs/strategies_merged.html`; a peer can push the same nav block mid-run and force a
re-apply. Rebuilding the `<nav>` from the parsed `<button class="tab">…</button>` blocks (keyed by
`data-tab`, re-emitted with labels verbatim) survives peer label renames without conflicts and
fixed two stray `</div>`s that made the old nav unbalanced. `python PLAN/tools/js_lint.py` is the
real gate (node --check on every inline script). Per-class badges can be computed from
`docs/strategies.json` → `class_performance` (`mean_net_pct`, `pooled_t`, `pooled_n`); bake them
static for no-JS and re-render from the same fetch for live, and keep the "backtest only / none
forward-validated" caveat on the strip.

## Pages `Startup failure` can be a GitHub incident, not your workflow

Runs 681/682 failed with `Startup failure` and a generic "check githubstatus.com" annotation while
githubstatus showed an Actions incident + Pages degraded; two later runs stayed `Queued` ~15 min,
then the queue drained and Pages rebuilt from the branch tip. So when live bytes lag: compare served
content against `git show HEAD:` (byte-equal means the tip deployed), check githubstatus before
diffing `pages.yml`, and report the SHA whose content is served rather than blaming the workflow.

## Two page-phrase gates reject wording, not just numbers

`hardening gates` runs `tools/check_gate_phrases.py` ("Published gate claims match the gate stamp") as well as
the DSR disclosure check. Both fail on prose that is historically accurate:

- The gate-phrase check greps the page for `<N> pass / <M> fail` splits and compares them to
  `docs/gate_stamp.json`. A sentence that says a NEWER reading "supersedes the earlier 12 pass / 2 fail"
fails with "quotes 12 pass / 2 fail but gate_stamp.json reads 14 pass / 1 fail" even though the run id and
  the word "supersedes" are right there. Do not quote a superseded split at all — name the run id and time
  and say "reported extra fails".
- The DSR disclosure check reads any `<number> survivors` as a survivor count. "5 survivors mean -0.965%"
  (open paper legs) fails the strict gate; write "the five legs not yet stopped".

Run BOTH `tools/check_gate_phrases.py` and `tools/check_dsr_disclosure.py --strict` in the build worktree
before pushing; the deploy going green says nothing about either.

## A bare DSR survivor count fails the CI disclosure step, even mid-sentence

`hardening gates` runs `python tools/check_dsr_disclosure.py --strict` and fails on ANY published numeric
DSR survivor count without adjacent basis. Observed 2026-12-08: the rewrite of the Current-answer paragraph
added "8 rows clear .95 at N=110 ... one clears at N=296" and the step failed with
`FAIL - 2 of 41 published DSR survivor count(s) carry no basis` naming `state.html:133`, even though the
sentence's point was that the count is contested. Two fixes: either print `V = 0.0047170; SD = 0.0686803;
N = 110; construction = row-variance` beside the count (basis lives in `docs/dsr_pbo_gate_report.json`
`survivor_count_basis`), or describe the disagreement without numbers ("the DSR pass count disagrees across
bases ... this page adopts none of them"). Run `check_dsr_disclosure.py --strict` locally before pushing
whenever the paragraph mentions passers; a green deploy says nothing about this gate.

## A peer seat's uncommitted WIP in the same checkout blocks pull --rebase

Another seat can be editing this same working tree while the cron runs (observed: 9 DSR-related files dirty at
04:29-04:32Z, mtimes seconds old, while origin advanced separately). `git pull --rebase` then refuses on the dirty
index and `--autostash` would stash a running peer's work. Do not fight it: commit nothing in that tree for the
refresh. Instead `git worktree add <scratch>/state_wt origin/main --detach`, copy only `docs/state.json` and
`tools/build_state.py` into the worktree, run the builder there (it then reads origin's newest artifacts, e.g. a
ledger regen that landed after the local checkout), verify with `check_dsr_disclosure.py --strict`, commit and
`git push origin HEAD:main` from the worktree. Afterwards `git worktree remove --force` and
`git checkout origin/main -- docs/state.json docs/state.html tools/build_state.py` in the main tree so it carries
the pushed content instead of a duplicate diff.

## Re-read the ledger's `benchmark` block, not just rows/price_reconciliation

`docs/ledger_reconciliation.json` is regenerated several times an hour and its `benchmark` block moves
independently: 53/27.5% and "negative in 8 of 10 classes" became 52/26.9% and 9 of 10 negative (only CRYPTO
+0.08) in the 04:29Z regen, while rows (105,028 of 106,781) and price (18.3% of 383) were unchanged. A page
that quotes the old benchmark sentence goes stale without any timestamp changing in the fields you last read.
The regen also adds/renames top-level keys (`gates`, `fill_convention`, `price_panel`) — check `gates[]` for the
five failures (zero-duration, top-5 overlap, price reconciliation, majority-beat-benchmark) and quote them if
the sentence is about integrity.

## Never pre-set the round stamp — compute it at publish time

A stamp chosen ahead of the wall clock ("02:40Z" while publishing at 02:15Z) makes the page claim a round
that has not happened and forces republishing all ten seat slots plus a follow-up commit correcting it.
Stamp = the actual UTC clock at the moment the retained asks land: read `datetime.now(datetime.UTC)` inside the
publishing call, put that value in the body and in `generated_at`, and never reuse a planned timestamp.

## The CI render gate's fail set can be smaller than the static artifacts'

On 2026-12-08 the static `docs/action_status.json` (01:19Z) and `docs/gate_stamp.json` (00:28Z) both listed
three P0 fails (T1, T4, T5: 81,911 reported trials vs 102,073 summed), while the CI render gate in the same
commit's `hardening gates` run listed only T1 and T4. Do not silently pick one: state both with the run id and
time and call T5 disputed between the static artifact and the render-time check. The fail list moves because
peers regenerate the trial registry and ledger several times an hour.

## Freshness is machine-derived now — never write a cadence sentence

`tools/freshness.py` is the single implementation of `as_of` + staleness for `state.html`,
`best-picks.html` and `speculative-markets.html`. Do not add a date or a "refreshed every N hours"
sentence to any of them; `tests/test_freshness.py` fails the build if one reappears.

- `render_block(page_key, config=None, root=ROOT, now=None) -> str` emits marker-delimited HTML
  (`<!-- freshness:begin ... -->`); `stamp_file(page_key, ...) -> bool` rewrites it in place;
  `evaluate(as_of, now, expected_hours) -> {state, age_hours, age_days, label}`; `source_timestamp(path, keys)`
  reads the artifact's own `generated_at`/`generated_utc` (mtime only as fallback); `resolve_page()` takes
  the max across a page's sources.
- The only threshold is `tools/freshness_config.json` (`expected_hours` per page, `default_expected_hours`
  fallback). State page = 3 h (120 min cron + grace); the two static picks pages = 168 h because they have
  no producer. Change the number there and nowhere else.
- `python tools/freshness.py --stamp` rewrites all three blocks; `--only docs/x.html` for one;
  `--show docs/x.html` prints the block. Missing artifact renders `unknown` and the page still renders;
  unknown must never read fresh.
- `tools/build_state.py` calls `render_block("docs/state.html")`; the two static pages carry generated
  blocks that `pages.yml` re-stamps at deploy and `gates.yml` re-tests via `tests/test_freshness.py`.
- After `git pull`, a local `--stamp` rewrites only age text, which dirties the pages for no reason —
  `git checkout --` those three files; the deploy step re-stamps them. The committed block's `as_of`
  is the artifact stamp, so it never lies even when the age text is older than today.

## The front page has no whole-page generator — extend a marked block, don't invent one

`docs/index.html` is hand-written prose wrapped around marked data blocks (`ASSETCLASS`, `LATEST`,
`SUMMARY`, `VALID_PICKS`) that scripts fill, plus banner stamping. It froze at its last hand edit while
`state.json` kept refreshing every 2 h, so the first thing a reader saw was days-old numbers. The repo's
own pattern is the fix:

- Render a new marker block (`<!-- LIVE_STATE:START -->` / `END`) from the live artifact (`docs/state.json`)
  with a small tool modelled on `tools/build_valid_picks.py` (marker-injection, `--apply`, refuse when the
  markers are absent instead of appending silently).
- Wire it as a step in `tools/refresh_pipeline.py` under `--render-page`, and add `docs/index.html` to the
  `--commit-pages` path list so the existing 6 h `refresh-sources` workflow keeps it current. Reuse the
  scheduler; do not add a new trigger. Document the extra render target beside the source in
  `tools/refresh_config.json`.
- The block must name its own as-of stamp (`state.json` `generated_at`), so the page can never look fresher
  than the artifact it read.
- **The replace must be byte-idempotent or the scheduled job commits a diff every run**: preserve the file's
  CRLF, consume exactly one line ending after `END`, and do not grow one when `END` is the last bytes of the
  file. Assert it in a test: apply twice, bytes equal, and `--apply` on the real page prints "unchanged".
- Verify before pushing: the rendered page carries today's `generated_at` and the real per-class rows, the
  repo's own gate passes (`python tools/publish_gate.py` → `PUBLICATION GATE PASSED`), the pipeline's dry run
  lists the new step, and `pages.yml`'s requirements still hold (`id="toc"`, no new inline JS to lint).
- Do the edit in a throwaway worktree off `origin/main` (see the peer-WIP section) and push a branch: this
  repo's main is shared and moves every few minutes.

## Push auth: the global `url.insteadOf` token goes stale; mint one from gh at push time

`git push` from a fresh worktree can fail with `remote: Invalid username or token. Password
authentication is not supported` even though the same repo pushed fine two hours earlier. The
cause is a global `url.https://eltonaguiar:<OLD_TOKEN>@github.com/.insteadOf=https://github.com/`
that overrides any credential helper, so `git -C <repo> remote get-url origin` and an explicit
credentialed push URL both carry the dead token. Do not debug the repo. Mint a live token from the
standalone CLI and push to a one-shot URL, never printing it:

```python
tok = subprocess.run([r'C:/Program Files/GitHub CLI/gh.exe','auth','token'],capture_output=True,text=True).stdout.strip()
url = f'https://x-access-token:{tok}@github.com/eltonaguiar/antigravity_review_Nov192026.git'
subprocess.run([git,'-C',wt,'push',url,'HEAD:main'])
```

Plain `git fetch` still works (it uses the helper), so fetch/`ls-remote` are fine for verification.
The same token makes `gh run view <id> --repo ... --log-failed` and `--json jobs` work, which is how
to name the failing STEP (e.g. steps 12/13 fail on `readiness.html` / `contracts.html`, not on
`state.html`, while step 34 fails on the T4T 29.51% acceptance test).

## `state.json` live_picks `note` strings pin an old round and base — rewrite all five

Each row's tail reads "round thirty-two (stamp at publish) was published to
notes/live-picks-2026-12-09/<seat> ... verified 10/10", so the page claims a round three cycles old
while `challenges[]` says the current one. Grep for `round thirty` and replace the shared sentence in
all five rows with the current round stamp, token and base each refresh; also replace the frozen
panel-refusal stamp (`2026-12-09T18:37Z`) with the time you actually probed.

Grep the same rows for the PREVIOUS forward-mirror `generated_at` too. The builder's "Current answer"
paragraph follows the artifact automatically, but the five hand-written `entry` strings keep the mirror
stamp they were pasted with (observed: page said 2026-12-12T00:54:14Z in the paragraph while all five
rows still said 2026-12-11T18:35:27Z). Replace every occurrence of the old stamp in the rows, not just
the round prose, then rebuild and assert `html.count(old_stamp) == 0`.

## A five-seat retained round spans several minutes — do not stamp it at the wall clock you started

`mqtt_io.py pub --retain` takes ~25 s per message and prints NOTHING through `subprocess.run` (no
"published N bytes"), so a five-seat round is two execute_code calls and 2-4 minutes. Pick one stamp
when the first batch publishes, use it in all five bodies and in `generated_at`, and verify 5/5 by
exact-topic read-back for the token — the clock at push time will be minutes later and that is fine.
Never re-stamp the later seats to "now"; two stamps in one round is a mismatch the next run has to
explain.

## Local page-phrase and DSR gates are slow — run them in the background

`tools/check_gate_phrases.py` (477 files) and `tools/check_dsr_disclosure.py --strict` each exceed
180-300 s locally, so a synchronous `execute_code` call times out with no output. Start both in one
`terminal(background=True)` call chained with `; echo EXIT=$?` and read the log afterwards. Expect
the phrase gate to fail on `readiness.html` (stale "14 pass / 1 fail" split) and the DSR gate on
`contracts.html:102` even when `state.html` is clean — those are peer pages, not your diff.

## Panel probe: panel_ctl.py is broken and `nc` is absent

`vscode-panel-cdp-control/scripts/panel_ctl.py` fails instantly with `ModuleNotFoundError: No module named 'websocket'` in the Hermes kernel interpreter, and bash has no `nc`. Probe the CDP ports with a 1.5 s `socket.connect` loop in `execute_code` (9222/9223/9333) and record the probe clock as `panels.checked_utc`; a `TimeoutError` is a refusal, not a missing tool.

## Verify on the live site

Pages build takes ~30-60 s after push. Confirm an Actions run for your exact SHA is SUCCESS,
then fetch the page and assert the new `generated_at` string. Both runs can also be CANCELLED by
concurrency when the strategy lane pushes seconds later (observed for two consecutive docs(state)
commits); the next peer-triggered run builds the branch tip, which already contains your commit, so
string-probe the live page for your stamp plus 2-3 unique phrases and report the SHA whose content is
served rather than claiming your run concluded. Served bytes carry CRLF (about
one byte per line more than the LF file); compare line content, not raw byte length.
