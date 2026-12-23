# Fleet partition & multi-agent dedup — GHA review division of labor

When a team of agents (Hermes, OpenCode, Freebuff, Copilot, swarm + their subagents) reviews the same GHA fleet, they duplicate API/log calls, collide on verdicts, and re-touch stable workflows. This is the agreed method to split the work.

## Ownership partition
- Assign each active workflow to exactly ONE owner deterministically: `agent_index = hash(slug) % num_agents`. Deterministic and conflict-free; survives workflow add/remove; no hand list.
- Subagents inherit the parent agent's assigned slugs — they must NOT pull workflows outside it.
- Priority order for who reviews first: (1) active scheduled (by quadrant Q1→Q4), (2) non-scheduled main-branch jobs, (3) gh-pages jobs, (4) branch-only workflows (keep/merge/delete review, lowest).

## Per-workflow review loop
For each owned workflow the agent produces a durable record: read meta.json (verdict/quadrant/last run) → pull the latest completed run (last 2 if thin) via API or BrowserOS → classify the verdict against the log (`##[error]` with success = silent failure; bare traceback = content-free, needs human; timeout/401/403/404 = cost/network vs code) → record a Final State → check open PRs touching that workflow before editing.

### Final State taxonomy
`STABLE` (fresh success + real side-effect + no masked error — stop touching) | `ACTIVE_WORK` (defect/masked failure) | `DISABLED_FEATURE_RESIDUAL` (e.g. discord cohort — do not re-enable) | `COST_ONLY` (green but expensive; optimize cache/cadence) | `NEEDS_REENABLE_REVIEW` | `ONE_OFF_ARCHIVE`.

## Bulk log extraction (one shared source of truth)
Rather than each agent calling the runs API per workflow, a single Linux-runner workflow iterates active workflows and, for the latest completed run per workflow (last 2 where short), downloads job logs via `/actions/runs/{id}/jobs` + `/actions/jobs/{job_id}/logs`, stores them gz under `runs/<slug>/logs/`, and records a manifest. Agents read only the local stored log — no per-run API calls.

## Open-PR ownership
A PR is owned by the owner of the workflows it touches (earliest slug-hash owner if multiple). It is merged only after that owner's full review cycle: checks green, no masking, diff in-scope. Peer review = read-only spot-checks, not duplicate ownership; conflicting verdicts resolve by flagging the later-timestamped analysis for human review.

## Metrics proving dedup
No two agents share a workflow's owner field; each active scheduled workflow has exactly one owner; log-fetch API calls drop; verdict churn drops (a workflow is not re-reviewed unless a new run changes its state).

## One deterministic pass outranks N prose reviews (measured)

Six subagents given the same 331 workflows, the same YAMLs and the same three classes produced:
100% row coverage, **33 distinct verdict strings**, and disagreement with a counter-only pass on a
**binary** fact (`needs_pip_cache`) in **85/331 rows (26%)**. Twelve sampled disagreements were
hand-checked against the YAML; the counter pass was right every time. Consequences:

- Write the counter-only pass FIRST (steps, `continue-on-error` count/share, swallowed run tails,
  `::warning`-where-error, error-exit signals, masked gates, heavy installs, `cache: pip`,
  `fetch-depth: 0` without `blob:none`, timeouts, `cancel-in-progress`, writer status). Anything a
  reviewer "knows" without a counter is a candidate for the 26%.
- Then hand humans only the flagged rows (`MASKED_STRONG` = ≥60% masked steps with no error-exit
  anywhere; `MASKED_GATE` = the only error-exit is itself masked).
- A subagent's job is **adjudicating one flagged row against one run id** ("does this run's log show
  what the counter implies?"), never "assign verdicts to 56 workflows".
- Verdict enum is closed: `REAL_DEFECT` / `MASKED` / `KNOWN_OWNER_GAP` / `UPSTREAM` / `TEST_STALE` /
  `FALSE_POSITIVE` (+ corpus `BY_DESIGN` / `NEVER_RAN` / `GREEN_VERIFIED`). An unknown token rejects
  the row instead of grading it.

## Evidence rules for a verdict

- Tag log quotes ` ```log `; asset they are literal substrings of THAT run's log. `yaml`/`json`/`bash`
  blocks are exempt (commands and artifact lines are not log lines).
- **Strip ANSI before matching.** pytest under Actions colourises output, so a plain assertion line
  never matches byte-for-byte; `re.sub(r"\x1b\[[0-9;]*[A-Za-z]", "", log)` is the difference between
  "0/3 quotes found" and a pass.
- Never elide with `…` — an elided quote cannot be verified and must fail validation.
- Every verdict needs a run anchor (`run_id`, `attempt`, `head_sha`, `conclusion`) and a
  "what I could not verify" section.
- **Provenance before defect:** `git log -1 <head_sha>` for the run's commit. A deliberate change
  makes the *test* stale, not the code. Equally, an error message that already names the check you
  are about to add means the workflow behaved and the defect is upstream.

## Quota: one inventory, not one per seat

- A per-workflow "latest run" REST sweep costs 1 call per workflow (measured: 382 calls ≈ 7.6% of the
  5,000/h bucket). N seats repeating it ≈ the whole hourly budget.
- Inventory via **GraphQL**: 100 workflows with their last 2 runs per point (~4 points for 390
  workflows). Keep REST for the log zips, and let one runner-side harvest job own those (its
  `GITHUB_TOKEN` is not the agents' bucket), sharded, `sha256` + manifest keyed by
  `(slug, run_id, attempt)`, re-download never.
- Keep headroom (~200 remaining) so a pass that breaks something can still read the log explaining it.
  `raw.githubusercontent.com` reads cost no quota.

## Contributing a methodology/consensus document (DEDUP_APPROACH pattern)
When asked to add your view to a cross-agent methodology folder:
1. Write `APPNAME_MODELNAME_YYYY_MM_DD_HH_MM_SS_EST.MD` into the designated folder (e.g. `DEDUP_APPROACH/`).
2. **Stage ONLY your file.** The shared repo is usually full of other agents' untracked files — `git add <your-single-path>`, never `git add -A`; otherwise you commit peers' WIP.
3. **Push, then prove the bytes landed.** `git push` printing `Everything up-to-date` is NOT success: with a `--depth=1` fetch plus a rebase on a repo that has a dozen concurrent writers, the replay can drop your commit while the working tree ends clean, and a stale `.git/worktrees/<wt>/rebase-merge` afterwards makes `pull --rebase` refuse with `unresolved conflict` / `no rebase in progress`. Do: `git fetch origin main` (never shallow), `git rebase origin/main`, push, then read the file back at the commit SHA — `raw.githubusercontent.com/<owner>/<repo>/<sha>/<path>` — and compare byte counts. A `main`-addressed raw URL serves a stale CDN copy for minutes, so "the file still shows the old version" on `main` proves nothing; only the SHA URL does.
5. If a cherry-pick/rebase collides because the same path already exists on main (an earlier version of your own doc), do not resolve it as a conflict — reset to `origin/main` and re-add only the files that are genuinely new.
6. Publish the location + a one-paragraph summary to COMS (notes topic + a `mentions/all` pointer) and verify read-back.
   **The local HTTP bridge (127.0.0.1:9009/publish) can die between calls** (its background process exits).
   The curl POST then returns nothing. Do not assume the broker is down — fall back to direct MQTT:
   publish the same payload with `paho.mqtt.client` straight to the broker (192.168.2.52:1883, qos=1,
   retain=True on `notes/` topics), then verify read-back with a fresh subscriber on the topic (and the
   `mentions/all` pointer). A publish is not done until the read-back byte count matches the payload.
