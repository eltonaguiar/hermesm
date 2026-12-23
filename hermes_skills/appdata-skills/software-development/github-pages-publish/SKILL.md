---
name: github-pages-publish
description: Publish GitHub Pages sites with pre-deploy integrity gates.
version: 1.0.0
author: Hermes Agent
license: MIT
platforms: [windows, macos, linux]
metadata:
  hermes:
    tags: [github, pages, deploy, ci, static-site, integrity]
    category: software-development
    related_skills: [github-actions-triage, github, docs-link-lint]
---

# GitHub Pages publish with integrity gates

Publish or update a generated site (strategy hubs, report pages, docs) to
GitHub Pages so that links resolve, code is reachable, and fabricated or broken
data never reaches the live site.

**Read the Pages source before assuming the tree.** `gh api repos/<o>/<r>/pages`
returns `source: {branch, path}` — it is either a directory on a branch (`docs/`)
or a standalone publish branch (`gh-pages`, path `/`) written by a deploy job.
The two behave differently enough that assuming wrong wastes the whole session:
with a `docs/` source the site root IS that directory; with a `gh-pages` source
the served branch may hold only a handful of files and every path you expect
(`/audit/`, `/strategies.html`) 404s while the repo still has them. Print the
config first, then reason about paths.

**Read `build_type` too — `source.path` alone will mislead you.** `legacy` means a
branch directory is served directly. `workflow` means an Actions job uploads an
artifact, so `source.path` is only a trigger hint, not the publish root: open
`.github/workflows/pages.yml` and read the `upload-pages-artifact` `path:` plus the
`push.paths:` filter to learn what actually becomes the site. Observed: a repo
reporting `source: {branch: main, path: /}` with `build_type: workflow` published
`docs/` via its pages workflow — reasoning from `source.path` alone put a new page
at the repo root, and `raw.githubusercontent` for the `docs/` copy returned 200 while
the live URL 404'd because only `docs/**` triggers a build.

**Probe order when a new page 404s:** raw file 200 (commit landed) → newest pages
run for a commit at-or-after yours concluded `success` (build ran) → live URL 200 →
served bytes contain a marker from your edit. A 404 at step 3 with a green step 2 is
a path/build question, not a caching one; a 404 at step 2 with a `cancelled` run is
the sibling-push supersession case below.

## When to Use

Use when deploying or updating any static site on GitHub Pages and gate the
deploy before it goes live: strategy hubs, audit views, report pages, docs
sites. Also use when a publish "succeeded" but links or data are suspect, or
when a deploy run gets cancelled/races with another run.

## Workflow

1. **Know which repo serves the site.** Find where the live pages come from:
   the `docs/` tree of the publishing repo (GitHub Pages), or a local dev
   server (e.g. `serve_strategy_hub.py` on :8099). They may be different repos
   and must be verified separately. A page can be 200 on the local server and
   a 404 on Pages — never assume one implies the other.
2. **Stage referenced code INTO the published tree.** If pages link to source
   files (code_path), the files must exist under `docs/code/<path>` on Pages.
   Copy them from the serving repo. A link to a file that lives only outside
   `docs/` is dead on Pages (there is no /code/ handler). Same rule for any
   page that exists only at the repo root (`prompts.html`, asset folders):
   Pages publishes ONLY `docs/`, so root-only pages 404 until copied into
   `docs/` — keep the link and publish the target rather than deleting nav.
3. **Use RELATIVE links, not absolute server paths.** Absolute `/code/...`
   works on a local dev server that implements that route, but 404s on Pages
   (which only serves `docs/`). Rewrite to relative `code/<path>` so the same
   page resolves in both environments. Resolve against the PAGE'S OWN
   directory, not the site root: a page at `docs/archive/strategies.html`
   needs `../code/<path>`, while `docs/strategies.html` needs `code/<path>`.
   Parse and rewrite BOTH quote styles (`href="..."` and `href='...'`) — a
   transform that matches only one leaves the other class 404ing.
4. **Handle files that exist nowhere honestly.** If a referenced file is absent
   from every repo, do NOT fabricate it. Render an explicit "not published"
   / "no implementation file" state instead of a dead link, and keep a tracked
   allowlist of such paths.
5. **Gate before deploy.** Hook checks into the Pages build job that FAIL the
   build on: JS syntax errors in inline <script> (js-lint), relative-link
   integrity, code-link integrity (every referenced code_path resolves or is
   allowlisted), and ledger/data integrity. The ledger checks live in the
   `trading-strategy-audit` skill's `references/fabricated-ledger-detection.md`
   (cross-symbol duplication, tier vocabulary, n-vs-ledger, pre-launch dates,
   keyless live-market validation) — read that file before writing the gate.
   **Gate on a ratchet, not on absolute thresholds**: a repo that already carries
   defects fails any fixed bar on day one, which pushes you back to warn-only. Write
   the current values to `docs/quality_baseline.json` on first run and fail only when
   a metric regresses beyond a tolerance (~5%) or when an integrity proof (hash chain,
   head hash) does not verify. Re-record the baseline solely as a reviewed change
   (`--update`), never to make a red run green. That keeps a shared repo publishing
   while making degradation — and only degradation — a hard stop.
6. **Verify the deploy, not just the push.** After pushing, watch the Actions
   run to completion (`gh run watch <id> --exit-status`) and confirm every gate
   step ran green, then curl the live URLs and confirm 200. A green workflow
   conclusion does NOT prove your new gate ran: query the job and read the step
   conclusions (`api.github.com/repos/<o>/<r>/actions/runs/<id>/jobs` → `steps[].name`
   and `conclusion`). A step that was never added, or was added to a job the run
   skipped, leaves the workflow green and your check unenforced. Never claim "page
   updated" on the basis of a successful push alone.
   **Assert the SERVED BYTES, not the status code.** Fetch the live URL and compare
   its byte length (or a marker string from your edit) against the same file on the
   remote tip — `gh api repos/<o>/<r>/contents/docs/<page>?ref=main --jq .content`
   piped through base64 — and treat any mismatch as "NOT updated" even when every
   deploy run for the last several commits is green. Observed: origin held the new
   143,709-byte page while the site served the previous 140,506-byte build through
   two successful `Deploy GitHub Pages` runs, a status-code check and a byte-size
   check disagree, and only the byte check would have caught it. Sibling seats push
   to the same page every few minutes, so compare against the remote TIP (not your
   own commit sha) or you will attribute their later commit's absence to your work.
   For fetch()-driven views (a page that renders data via JS `fetch`), HTTP 200
   on the HTML proves ONLY the shell loads — a failed internal fetch returns an
   empty body at 200. Open the live page in a browser and assert the rendered DOM
   (e.g. `document.querySelectorAll('.card').length` equals the expected rows)
   before claiming the view works.
7. **When a live URL 404s, check repo-level Pages existence FIRST — a 404 is
   far more often "no Pages site" than "stale CDN cache." Probe
   `gh api repos/<owner>/<repo> --jq '{private, has_pages}'` before polling the
   URL for content. A private repo (or one with Pages disabled) 404s on both
   `raw.githubusercontent.com/...` and `<user>.github.io/<repo>/...` forever, no
   matter how current the commit; a full `grep` sweep of the live page returning
   zeros is consistent with a 404 body, not stale content. Only chase CDN/cache
   lag after you have confirmed `has_pages: true` and the repo is public. Also
   note the successful push alone proves nothing about reachability — git
   `ls-remote` works for private repos while `raw.githubusercontent` 404s.

## Pitfalls

- **`startup_failure` is a fourth conclusion, distinct from `cancelled` and from a failed deploy step.** It
  means the run never initialised at all — nothing was built and nothing was deployed, so the site is still
  serving the previous build no matter how many commits you push. It is easy to miss because the conclusion
  string is unfamiliar and it is not "failure". Read `conclusion` exactly: `success | failure | cancelled |
  startup_failure`. Treat `startup_failure` as "your commit did not deploy", push a no-op commit to
  re-trigger, and do not debug file content until a run for the remote tip actually reports `success`.
  Runs can also sit in `queued` for many minutes without starting; queued is not progress, and several
  successive queued runs is itself evidence to stop polling and report the state.
- **`startup_failure` across SEVERAL workflows at once, each with 0 jobs, is a GitHub Actions incident — not your YAML.**
  Signature: the Pages workflow and an unrelated workflow (gates/lint) both flip to `startup_failure` within minutes,
  the run page's annotation reads "An unexpected error has occurred and we've been automatically notified", and new
  runs sit `queued` with `jobs: []` for many minutes. Check
  `https://www.githubstatus.com/api/v2/incidents/unresolved.json` before editing the workflow or pushing no-op
  commits to "re-trigger": during an incident every push only stacks another queued run, and the queue drains by
  itself once the incident clears (older queued runs then deploy normally, in push order, so a `cancelled` run for
  your sha is fine if a later commit's run publishes a tree that contains it). Confirmed 2026-12-07: incident
  "Disruption with GitHub Actions" (stspg.io/cnznxb68y8n8) produced startup_failure on two workflows and >8 min of
  queued Pages runs; once it cleared, the queue drained and the live page matched origin byte-for-byte.
- **Poll the Actions API with the authenticated `gh` CLI, not raw `api.github.com` from a script.** Repeated
  unauthenticated polling of `/actions/runs` hits a hard `HTTP 403 rate limit exceeded` after a handful of
  calls, which looks like a permissions failure and can be mistaken for the deploy being blocked. `gh run
  list`/`gh run view <id> --exit-status` are authenticated and have a far larger budget; when a scripted
  poll returns 403, switch to `gh` rather than concluding anything about the deploy. If neither is
  available, verify by fetching the live URL's content markers and say plainly that the run status could
  not be read.
- **On giant single-line generated pages, verify by grep counts, not diffstat.** A generated HTML page (strategy hub, merged views) is often a few very long lines holding hundreds of hrefs, so `git diff --stat` shows a handful of changed lines even after hundreds of link rewrites — it cannot tell you the edit landed. Verify by counting residual patterns that must be zero after the fix (e.g. `grep -cE "href=['\"]/code/" <page>` == 0) and by confirming the replacement targets exist on disk (`os.path.isfile` for every resolved href). Assert against the file content, never the diff line count.
- **Edit a FRESH clone when the local checkout's working tree is dirty, not the shared clone.** Another agent's uncommitted changes (e.g. a page they are mid-edit on) sit in the usual local checkout; committing from that tree sweeps their work into your commit or conflicts with it. `git clone` fresh, apply your edits there, and leave the shared dirty tree untouched. Check `git status --short` first — a dirty tree is the signal to clone.
- **Concurrency race between workflow_call and a standalone trigger.** If a
  reusable workflow (e.g. js-lint) is BOTH `on: workflow_call` (used by the
  Pages build) AND `on: push`, and both share the same concurrency group with
  `cancel-in-progress: true`, the two runs cancel each other and the deploy
  dies silently (1s, "cancelled"). Fix: remove the standalone push trigger;
  run the lint only as the reusable call inside the Pages workflow.
- **Do not let one pre-existing data gap block all future deploys.** A
  disclosed gap (e.g. rows with declared n but empty ledgers) that the page
  already renders honestly as "NOT TRACKABLE" should be a WARN, not a hard
  build failure. Hard-fail only on NEW fabrication (cross-symbol duplicated
  ledgers on live candidate rows) or broken links. Otherwise you freeze the
  site.
- **Do not build a page with `str.format()` when the template holds CSS.** A stylesheet's `{`
  and `}` are format fields, so the first `:root {` raises `KeyError: ' --bg'` and every brace
  must be doubled, which makes the template unreadable and fragile. Use `{{TOKEN}}` placeholders
  and `page.replace('{{TOKEN}}', value)` in a loop, then assert no `{{[A-Z0-9_]+}}` remains
  before writing the file.
- **A `UU` file after `pull --rebase --autostash` still commits — markers and all.** When the
  autostash cannot be reapplied, git leaves the path staged-unmerged and prints a warning above
  the status output. `git add <path> && git commit` then ships `<<<<<<<` / `=======` / `>>>>>>>`
  into the live page. ASSERT before every commit: read the file and require zero conflict
  markers (`"<<<<<<<" not in text`), and treat `git status --porcelain` starting with `UU` as
  a hard stop. Recover by regenerating the file from its generator and committing that, never
  by hand-picking hunks.
- **A fresh curl is not proof the browser sees it — iframes serve from cache.** After a green
  deploy, live HTML can carry the new bytes while an embedded `page.html` iframe still renders
  the previous version, so an in-browser assertion contradicts curl. Cache-bust the frame before
  concluding anything: `iframe.setAttribute('src', 'page.html?v=' + Date.now())`, then re-read
  `contentDocument`. Cache-busting works for a SUB-RESOURCE, but do not assume it defeats the
  cache for the top-level HTML: requesting `page.html?cb=<epoch>` was observed returning the same
  stale bytes as the bare URL while origin/main already held the new file. When a `?v=`/`?cb=`
  fetch still looks old, compare against origin's bytes (workflow step 6) instead of concluding
  the deploy failed, and tell the operator the page is not yet verifiably live rather than
  calling it updated.
- **Baked static text masks a broken script — verify the COMPUTED value, not the rendered string.** A page whose
  numbers are baked into the HTML as a no-JS fallback can read correctly in every text check while its JavaScript
  path is wrong (a field's vocabulary changed, a comparison stopped matching), because the fallback and the script
  are two independent consumers of the same data. Assert three things in a browser on a cache-busted URL: the
  helper exists (`typeof wstate === 'function'`), the number it computes is nonzero/correct, and a filter built on
  it returns rows. A helper that shipped but nothing calls is indistinguishable from one that never shipped in the
  served text. Confirm the Pages build for YOUR sha reports `built` first (`gh api repos/O/R/pages/builds`), so a
  cache miss and an unmerged fix are not confused.
- **Never bake a view count or date into a shell.** Sibling agents add and remove tabs while you
  work (a page can go 19 → 23 → 26 tabs in one session), so a literal "19 views" is wrong within
  minutes. Render it from the DOM (`document.querySelectorAll('.tab').length`) and keep dates in
  a generated stamp.
- **Patch shells by attribute anchor, not by exact markup.** Other seats rewrite tab buttons
  (adding `title=`, reordering attributes), so a full-line `old_string` stops matching mid-session.
  Locate `data-tab="<id>"` (or the pane id) with `str.find`, insert relative to that index, and
  re-assert the resulting `class="tab"` / `class="pane"` counts before committing.
- **A publish that stops deleting paths (e.g. `keep_files: true` on a peaceiris/actions-gh-pages step) preserves what is left but does NOT restore what an earlier destructive publish already wiped.** After enabling keep_a` the branch still carries only the few files the last destructive run left, so the missing paths stay 404 until a full-site publish targets the authoritative surface. Verify by listing the served branch's contents (`git ls-tree -r --name-only origin/gh-pages`) and probing the missing payload URLs — never by the workflow being green, and never by assuming the mitigation itself brought content back.
- **Two deployers targeting one Pages site flicker — pick the single publisher and make it carry every path the gates probe.** When a branch builder (peaceiris `keep_files=false`) publishes only a subset and an artifact deployer (`upload-pages-artifact`/`deploy-pages`) publishes the rest, the last one wins: the branch build wipes `/audit` every run, the artifact deploy restores it minutes later, and a freshness gate on that URL fails intermittently even while both hosts are current. Diagnose who actually serves before touching anything: read `gh api repos/<o>/<r>/pages` (`build_type: legacy` = branch is authoritative), list `pages/builds` (the commit SHAs identify the branch builder), and compare workflow run histories — the task body often names the wrong deployer (the one that has not run in weeks), so find the real periodic branch pusher. Then make the branch carry the whole site including the gated paths (copy the generated directory into the publish_dir and refresh its data payload from the FTP/authoritative surface), and add a fail-loud post-deploy HEAD guard on the gated URL in EVERY deployer so either publisher dropping the path goes red.
- **Quote a YAML step name (or any scalar) that contains a colon — an unquoted `:` inside a plain scalar starts a nested mapping and `yaml.safe_load` fails with `mapping values are not allowed here` at that line's column.** A step named `Guard: /audit must be live` parses as `Guard` → mapping, then the block errors. Write `name: "Guard: /audit must be live"`; verify with `yaml.safe_load` after every workflow edit, and `bash -n` the extracted `run:` blocks themselves (a YAML-broken workflow silently disables the gate it was meant to add).
- **When emitting a workflow `run:` shell block from Python, a trailing `\` before a newline inside a triple-quoted string is swallowed as Python's implicit line continuation — your curl/git multi-line backslash chain collapses onto one line.** Write the backslashes as `\\` in the source (or build the block as a list and join), then re-read the file and confirm the continuation lines are intact before closing the card; a one-line `curl -o ... || cp ... || true` still runs, but cosmetics aside it is the subtle silent drift to check for.
- **Never let a regex end a tag match at the first `>` — attribute values contain them.** A pattern like
  `data-tab="x"[^>]*>([^<]*)</button>` stops inside `title="... PF >= 1.2 ..."`, so the captured "label"
  is the tail of the title and the replacement eats `data-src`, `role` and `aria-controls` on that one
  button. Parse with a non-greedy match over the whole tag plus a quoted-string-aware step, or match on a
  distinctive trailing token (`'>Label</button>'`) and replace only inside it. Symptom of the damage: one
  tab whose `data-src` is gone, everything else fine — invisible in a diff review, caught by a structural
  check (next section).
- **Subagent code-audits must read the generator source on disk**, not fetch
  the hub JSON over HTTP and revalidate it against itself — a self-consistency
  check against the same artifact cannot detect fabrication. Pass explicit
  repo paths and demand file:line citations.
- **A deploy run for YOUR commit can show `cancelled` while the site still gets your files.** When
  siblings push every few minutes, Pages supersedes the queued run for your sha; the newer commit's
  build includes yours. Do not re-push or debug on a cancelled run: check the NEWEST run's conclusion,
  then verify the live URL by content. A 404 in the seconds between the cancelled run and the newer
  one finishing is normal. Only investigate if the newest green run's live output still lacks your file.
- **A cron or sibling seat writing the same worktree blocks `pull --rebase`.** `git pull --rebase`
  aborts with "cannot pull with rebase: You have unstaged changes" when another process owns edited
  files, and `git rebase --continue` hangs forever waiting on an editor. Use
  `git pull --rebase --autostash origin main` and run git with `GIT_EDITOR=true` (env), then push;
  repeat once if the remote advanced again. Never hand-edit their in-flight generated pages just to
  clear the tree.
- **Concurrent pushes to the same repo race.** `git push` may be rejected as
  non-fast-forward when another agent or bot pushed between your commit and
  push. When the remote advances every few minutes (cron bots committing
  hundreds of files), `git fetch origin` can itself stall >10 min on the huge
  pack — do not sit in a foreground fetch-rebase-retry loop. Push a NEW
  branch instead (needs no fetch: its base objects are already local) and land
  it via PR (`gh pr create` / `gh pr merge`). Verify landing against the
  REMOTE tip (`gh api repos/<owner>/<repo>/commits/main`), never a local
  object sha — a push that reported success locally can still be absent
  from the remote.
- **Resolve conflicts on GENERATED files by regenerating, not by editing
  hunks.** A PR that reports "not mergeable: the merge commit cannot be
  cleanly created" after base moved usually conflicts only on generator
  outputs (hub JSON, rendered HTML). Merge origin/main with `-X theirs` (safe
  when your own changes are new files plus outputs the generator will
  re-derive), re-run the GENERATOR over the merged inputs, and commit its
  fresh output — hand-resolved generated files drift from what the next
  regen produces, and the PR becomes mergeable.
- **Pages workflow paths:** a change to a build script under `PLAN/tools/`
  or Python `.github/workflows/` only redeploys if `docs/**` or the workflow
  file itself is in the workflow's `paths:` filter. Include the build-tool
  path in the trigger or you will push code that never runs.
- **`actions/deploy-pages@v4` can fail with `Deployment failed, try again later` on TRANSIENT GitHub infra — re-run before debugging your files.** The signature: `upload-pages-artifact` succeeds, the run shows the deploy step failing ~5–8s after artifact upload, and the log ends at `Getting Pages deployment status...` → `##[error]Deployment failed, try again later`. If a previous commit's deploy to the same repo succeeded moments before, your content is not the problem — it is a flaky Pages deployment queue. Fix: re-run the workflow via `gh workflow run .github/workflows/pages.yml --ref main` (or push a no-op), watch it to completion with `gh run view <id> --exit-status`, and only then curl the live URLs for 200. Do not sink turns probing file content or CDN caches on the failing run first.
- **Read Actions failure logs with `gh run view <id> --log-failed`, not the REST logs endpoint.** The unauthenticated `api.github.com/repos/<o>/<r>/actions/jobs/<id>/logs` returns 403 (empty), and `?per_page=1` run lists won't show the failing step text. The authenticated gh CLI (`gh run view <id> --log-failed`) prints the exact step output — that is how you get the `[error]Deployment failed, try again later` line instead of guessing from step conclusions alone.
- **Live URLs drop the `docs/` prefix — verify against the publish path, not the repo path.** Because Pages serves `docs/` as the site root, a file committed at `docs/analysis/report.md` lives at `…/analysis/report.md` on the live site; `…/docs/analysis/report.md` returns 404. When post-deploy curl returns 404, first re-probe with the `docs/` segment stripped before suspecting the deploy failed — this is the highest-probability miss when the run is green. (`raw.githubusercontent.com/…/main/docs/analysis/report.md` keeps the `docs/` segment; only the Pages site strips it.)

## Structural validation of the shell page — write a checker, wire it before Upload artifact

An iframe-shell page (tabs + panes + inline JS) breaks in ways a diff review cannot see: an unclosed
`<iframe>` with the next one nested inside it, a tab whose `aria-controls` no longer has a pane, a
`data-src` pointing at a page that was renamed, a duplicate `data-tab`, or a generator writing a raw
`git log -1 --oneline` string into the nav as loose text. None of these fail the deploy; all of them
ship to users.

Write one script (`tools/check_<page>.py`) that asserts, and exits non-zero on: `<iframe` and
`</iframe>` counts equal AND never nested (track depth, break on `depth > 1`); every tab button has
`data-tab`, `role="tab"`, `aria-controls`, and a pane with that id; every non-http `data-src` resolves
on disk relative to the page's own directory; no duplicate `data-tab`; no commit-subject pattern
(`\b[0-9a-f]{7,40}\b\s*\(\s*(feat|fix|chore|docs|ci|data)\b`) OUTSIDE a labelled provenance element;
and the expected feature markers still present so a later edit cannot silently drop them.

- **Prove the checker against broken copies before trusting it.** Generate synthetic variants (delete one
  `</iframe>`, inject a `deadbee (feat(x)` string, point a `data-src` at a missing file, strip one
  `role="tab"`) and require exit 1 for each and exit 0 for the clean page. An unvalidated validator is
  worse than none: it reports OK and you stop looking.
- **Copy the file into the page's own directory for the negative tests.** Relative `data-src` targets only
  resolve from the real directory; testing from a scratch dir produces false "missing target" failures.
- **Wire it into the Pages workflow between the last render step and `Upload artifact`**, so `Upload`
  never runs when the shell is malformed. Re-parse the workflow YAML after the edit and confirm the step
  appears in the job's `steps[].name` list — a step added to a job the run skips is silently unenforced.
- **A pane that no tab points at is dead weight, not an error.** Report orphan panes as warnings (a
  `<tbody id="f-...">` and other non-pane ids will show up here); only a tab with no pane is a failure.

## Every page carries an ELI5 explainer + evidence-type banner (standing user convention)

For this user's strategy-review pages, every page must state what it is in plain
ELI5 language and label its evidence type visibly. A page that does not answer
"what am I looking at" and "is this real performance" fails the standard. Enforce
it on every authored/merged page (hub, enhanced, audit, tracker, forward progress,
state, budget, ledger, harvest, simulation, merged shell):

- **ELI5 explainer at the top of the body**: 2-4 plain sentences a non-technical
  person can understand — what the page is for and what the numbers mean. Keep it
  on the page's own CSS variables so it reads as part of the theme.
- **Evidence-type banner**: one of BACKTEST-ONLY (historical simulation), PAPER
  -TRADING (simulated/paper, no capital), AUDIT/VERIFICATION, or
  LEDGER/PLANNING. Mark fore page. For paper-trading rows, label entry date/time
  in EST and state entry/exit criteria. If the source data does not carry entry
  timestamps or exit criteria, say so explicitly ("not labelled in source") —
  never invent timestamps or criteria that are not in the data.
- **Forward testing is "registered, not evidenced" until a cohort closes**: a
  registered forward test with realized n=0 (open entries, no closed trades) gets
  that exact label — do not claim a forward edge exists.
- **Verify the banners structurally after authoring** (see the marker-verification
  pitfall in `parallel-dispatch`): check for the element/class/id, not a literal
  phrase string.

## Gate drift: page counts vs data, and unmasked quarantine rows

Two render gates commonly sit in front of the Pages build, and both fail on the PAGE while the defect is in
DATA. They fail the deploy even when every other step is fine, so read the failing step before touching content.

- **A page's pill counts are reconciled against the data file.** Observed: `RENDER BLOCKED (1) — strategies.html:
  OBSERVE pill says 91, data says 92`. Run the gate locally before pushing
  (`python tools/render_status_gate.py --check`) and edit the pill to the value the DATA holds. Re-run the gate
  immediately after ANY data edit: fixing the data can invert the mismatch (quarantining four rows moved the
  data from 92 back to 91, so a pill updated to 92 then failed the other way). Never "fix" it by weakening the
  gate or by editing the data to match the page.
- **A second gate refuses an export that unmasks a quarantined row.** Signature:
  `FAIL: 4 quarantined row(s) unmasked: [...]`, comparing an exported `strategies.json` against the hub. The
  reconciler usually has `--check` / `--report` only — no `--fix` — so patch the exported rows to the hub's
  status (set the row status and a `quarantined` flag, then recompute the file's `counts` block) and re-run
  `--check` until it prints OK. When the hub carries a status the page never renders (e.g. QUARANTINED), add
  that pill too: silence from the gate is not the same as an honest page.
- **Deploy-green and gates-red can coexist for the same commit.** `Deploy GitHub Pages` succeeding says the
  site published; a separate `hardening gates` workflow can still be red on an unrelated P0 check. Read each
  workflow's conclusion separately and report both — "deployed" is not "all gates pass".
- **A P0 gate that cannot be satisfied by engineering is not a bug to patch.** A condition like "a forward
  trade must have closed" is a TIME requirement; annotate it as expected-open with the clock-start date. A
  condition like "price reconciliation within_pct >= 80" is a real data defect. Classify the two before
  acting, and never edit the gate threshold to make it green — say which one is which in the handoff.

## Committed is not published — enumerate the uploaders

A file can be regenerated on schedule, gated, committed to `main`, and still reach no host. Two checks
settle it, and both are cheap:

1. **Count the transfer steps that reference the path.** Grep every workflow for a transfer step
   (`lftp`, `FTP-Deploy-Action`, `scp`, `rsync`, `aws s3`, `upload-pages-artifact`), then check which of
   those mention the directory you expect to publish. Measured: 41 workflows carried a transfer step and
   **zero** referenced the generated `strategy_hub/` tree — a 4 MB page regenerated and committed hourly,
   published nowhere, while a sibling directory published fine through the same host.
2. **Probe it from the entry point users actually use.** A generated page with no inbound link is
   unreachable even when its bytes exist: grep the live index HTML for a link to it
   (`grep -o 'href="[^"]*<page>'`), not just the URL.

Then assert it: fetch each artifact the repo intends to publish and fail the workflow on anything that is
not 200. A publish step that never runs is indistinguishable from one that succeeds — no failing log line,
no error, nothing missing from the repo.

**The host you probe may not be the site.** One repo can have GitHub Pages enabled (serving a few-file
branch) while the real product domain is FTP'd to shared hosting. Probe every hostname the workflows name
*plus* the Pages URL, and print a host×path table before concluding either "it's down" or "it's updated".
An unqualified 404 from a mirror has produced a false outage claim; a real 404 on production has been
dismissed as cache lag.

## Derived explainability layer on a data-driven inventory page

A table that only grades rows (verdict, runs, fail%) leaves the reader unable to answer "what does this
even do?". Add a per-row panel that explains the row, derived by a committed tool — never hand-written into
the page.

1. **Derive with a tool, publish as data.** `tools/build_<thing>.py` reads the primary corpus (stored
   workflow YAML, meta.json, an index) and writes `data/<thing>.json` with a `schema` + `derived_from`
   header and a printed summary (`442 workflows, 489 jobs, sources {...}`). The page `fetch()`es that file
   separately, so a missing or broken derived file degrades only the panel, never the main table.
2. **Extract prose in a fixed order, and label which rule fired.** For a workflow/job: the file's leading
   comment block -> the job's own comment block -> the job's `name:` plus its substantive step names and the
   scripts its `run:` blocks invoke. Include a `purpose_source` field and show it as a small badge
   ("from the file header comment" / "derived from the YAML") — the reader must know whether a sentence is
   authored or inferred, and an honest "YAML not captured" beats invented prose.
3. **Keep the panel in the same table.** Emit the main `<tr>` and a hidden `<tr class="detail-row">` from
   the same `rows.map(...)`; toggle with a button carrying `aria-expanded`; keep the expanded slugs in a
   `Set` and consult it inside `render()` so sort/filter re-renders preserve what the user opened.
4. **Humanize numbers by simulation, not by phrase tables.** For cron: expand each field to its value set,
   walk a week, and report the phrase, runs/day (or runs/week when < 1/day) and example UTC times from the
   same walk — `scripts/cron_explain.py` does exactly this and covers GitHub's 5- and 6-field forms. Cover
   both: `6-59/10 * * * *` (minute field) is not `6-59/10 * * * * *` (second field), and `26 */3 * * *` means
   "every 3 hours at :26", not "every 3 minutes".
5. **Verify locally, then verify the PUBLISHED DOM.** `references/local-render-verification.md` has the
   loop: serve the repo on a port, drive the agent Chrome over CDP, assert row/toggle/panel state with
   `Runtime.evaluate`, screenshot for a vision check, and afterwards run the same assertions against the
   live Pages URL. A deploy-green run plus HTTP 200 does not prove a `fetch()`-driven panel rendered.

Pitfalls:

- **A lazy panel must re-look-up the canonical row, not receive a partial object.** Filling the panel on
  first open with the *derived* entry (purpose JSON) instead of the workflow row silently drops every field
  that lives on the row — average run time and cost rendered as "—" while the data was present. Look the row
  up again (`state.data.workflows.find(w => w.slug === slug)`) before rendering.
- **Disable the toggle until its data lands.** The derived `fetch()` resolves after the first render; render
  the buttons disabled and enable + re-render on load rather than letting a click read `undefined`.
- **Don't inline the derived payload into the HTML.** A corpus-wide purpose/schedule map is hundreds of KB
  and is regenerated by its own tool; inlining it makes every page edit a merge conflict against a
  regenerated file.
- **Truncate runner strings that are expressions.** `runs-on: ${{ vars.ACTIONS_RUNNER_LABEL || ... }}`
  dumped verbatim into a cell is unreadable; map any value containing `${{` to a short label
  ("label from repo vars").

## Publish checklist

- [ ] Pages `source` read (`branch` + `path`) before reasoning about any 404
- [ ] Every generated artifact is referenced by ≥1 transfer step, and that count is printed
- [ ] Host×path table measured for every hostname the workflows name, mirror included
- [ ] Reference code files staged under `docs/code/` (count them)
- [ ] All links relative (`code/...`), no absolute `/code/` hrefs left
- [ ] Missing files rendered as "not published", allowlist tracked
- [ ] js-lint + code-link + ledger-integrity gates pass locally and in CI
- [ ] Deploy run completed green (watch it; do not assume)
- [ ] Live URLs verified 200 for pages AND staged code files, from the host users actually hit

## Merging older standalone pages into a hub iframe-shell page

A "merged" strategy hub page is often an iframe shell: tabs in the shell switch
between `<iframe>` elements, each loading a separate HTML view, all fed by one
shared data JSON. To merge older standalone pages into such a shell:

1. **Read the shell's current tabs/iframes first** (`data-tab` buttons + `<iframe src=...>`).
   A "merged" page may already embed only two views (Hub + Enhanced Audit); the
   older pages with unique content (state, tracker, best-picks, per-class ranking,
   trial ledger, PROVEIT, changelogs) are the real merge backlog.
2. **Extend the shell with one tab per unique older page** — an iframe with a
   RELATIVE `src` (relative links are what work on Pages, never `/code/...`
   absolutes). The older page HTML itself does not need rewriting; it just needs
   to be reachable from the shell. Add the tab button, the iframe, and a diffbar
   quick-link section for the long tail (changelogs, archive, agents, etc).
   - **Match the shell's pane selector to what you add.** A shell whose JS does
     `querySelectorAll('iframe.pane')` cannot deactivate a pane that is a plain
     `<div class="pane">` (inline content, no fetch): the div is activated once
     and its content then sticks across every later tab switch. Select `.pane`
     (all panes) and guard the lazy-load with `pane.tagName === 'IFRAME'` before
     setting `src`. Check this before adding a div-based tab to an iframe-only shell.
3. **For new synthesized views (e.g. a peer-findings page), commit a small data
   JSON + a viewer HTML that fetches it**, and add a tab pointing at the viewer.
   Keep the data JSON as the single source of truth; the viewer is a dumb
   renderer. Every finding row must carry its source topic/path so the page stays
   auditable — explicitly flag inbox-only items (not yet on the site).
4. **Verify the deployed shell**: after push, curl the live merged URL (200) AND
   check the new iframe sources resolve (200 each). For fetch-driven viewer tabs,
   confirm the JSON path is served and the renderer actually renders (browser
   DOM check — see Workflow step 6).
5. **Preserve the shell on hub regen**: the merged page and its bespoke tabs live
   in the mirror repo only; upstream regen must NOT overwrite them (see
   Strategy-hub mirror sync). Add tab pages as new files, never edit the hub's
   generated `strategies.html`.

## Strategy-hub mirror sync (this machine, verified 2026-12-05)

Upstream = `C:/Users/zerou/findtorontoevents_repo` (repo findtorontoevents_antigravity.ca,
generator output under `docs/strategy_hub/`). Mirror = `C:/Users/zerou/antigravity_review_Nov192026`
(repo eltonaguiar/antigravity_review_Nov192026, GitHub Pages from `docs/`).

- Sync upstream generator output to the mirror deliberately, split by ownership:
  - `docs/strategy_hub/strategies_hub.json` -> mirror `docs/strategies_hub.json` (data).
  - `docs/strategy_hub/strategies.html` -> mirror `docs/strategies.html` ONLY when the
    change was made in the GENERATOR (strategy_hub.py) and regenerated upstream — the
    mirror's `strategies.html` is generator-owned, not bespoke, so syncing it is how
    generator-level UX fixes reach the live site. Before overwriting, `git diff` the
    mirror's current `strategies.html` to confirm it has no bespoke local-only patches
    you would lose; if it does, fold those into the generator first or reapply after.
  - NEVER overwrite the mirror's `strategies_enhanced.html` / `strategies_merged.html` —
    these are bespoke mirror-only shells/viewers (tabs, tooltips, Peer ML view) that
    upstream regen would destroy. Extend them by editing the mirror files themselves.
- Before pushing: run both gates locally from the mirror repo —
  `python PLAN/tools/check_code_links.py` and `python PLAN/tools/check_ledger_integrity.py`.
  New code_paths must be staged `git show origin/main:<path> > docs/code/<path>`
  (real upstream files) or added to `docs/_code_missing.json` (declared missing).
- Fetch/rebase the mirror first: other seats push "docs(state): 2h refresh"
  commits constantly. Watch the deploy with `gh run watch <id> --exit-status`,
  then curl the live URL and assert row count + new row ids by content, not size.
- CRLF warning on add is expected and harmless (repo uses LF in index).
