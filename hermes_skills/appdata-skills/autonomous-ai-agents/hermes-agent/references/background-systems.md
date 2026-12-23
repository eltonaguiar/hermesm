# Durable & Background Systems

Four systems run alongside the main conversation loop. Quick reference
here; full developer notes live in `AGENTS.md`, user-facing docs under
`website/docs/user-guide/features/`.

### Delegation (`delegate_task`)

Spawn a subagent with an isolated context + terminal session.

- **Single:** `delegate_task(goal, context)`.
- **Batch:** `delegate_task(tasks=[{goal, ...}, ...])` runs children in
  parallel, capped by `delegation.max_concurrent_children` (default 3).
- **Background:** `delegate_task(background=true)` returns a handle
  immediately and keeps the parent loop going; the child's result
  re-enters the conversation as a new turn when it finishes.
- **Roles:** `leaf` (default; cannot re-delegate) vs `orchestrator`
  (can spawn its own workers, bounded by `delegation.max_spawn_depth`).
- **Not durable.** A backgrounded child is still process-local — if the
  parent process exits, the child is lost. For work that must outlive
  the process, use `cronjob` or
  `terminal(background=True, notify_on_complete=True)`.

Config: `delegation.*` in `config.yaml`.

**The default child route can silently defeat the fallback chain.**
`delegation.backends.model_map.default` names one option, and each option pins a
single `provider` + `model`. Children launched without an explicit `option` use
that pinned pair and therefore never consult the global `fallback_providers`
chain — so when that one endpoint is unhealthy, every child in a fan-out fails
identically within ~30s while the rest of the chain is healthy. Three failure
shapes: rate-limiting (`HTTP 429: No deployments available for selected model`),
**billing exhaustion (`HTTP 402: Insufficient Balance`)** — a provider whose
credits are gone fails with 402 on every child regardless of key validity — and
**context overflow ("conversation has grown too large to send to <model>")** on
small-context endpoints (e.g. gpt-oss-20b), which is not a config error and is
fixed by routing that option to a larger-context model. Read a batch where most
children fail with the same provider error as a configuration problem, not
capacity:

```bash
hermes config get delegation        # options, providers, and which is default
# rewrite the whole option map in one non-interactive call (back up config.yaml
# first — bulk nested-list writes are the corruption risk)
cp "$HERMES_HOME/config.yaml" "$HERMES_HOME/config.yaml.bak-$(date +%Y%m%d-%H%M%S)"
hermes config set delegation.backends.model_map.options \
  '[{"name":"paid","description":"healthy","provider":"<healthy>","model":"<model>"},{"name":"paidcheaper","description":"dead","provider":"<dead>","model":"<model>"}]' \
  --force
hermes config set delegation.backends.model_map.default paid
```

Keep the unhealthy option defined (callers can still request it explicitly with
`option=`), just stop making it the default. Verify the resolved mapping after
the write, and **prefer a provider the current session is already proven to be
running on — that is the one piece of health evidence you have.** Then prove the
route with a live test: spawn one trivial child with no `option` and confirm it
returns (a child that dies on the same 402/429 before doing any work means the
default is still wrong) — do not declare the fix done on config output alone.

**A delegation "Connection error" is often a route pointing at the wrong host,
not a dead model.** When every child on an option fails with a generic
`Connection error`, grep the gateway log for the exact URL the worker used
(`grep 'provider=. base_url=' "$HERMES_HOME/logs/gateway-stdio.log"`) — that
one line names the endpoint actually hit. A custom provider block can carry BOTH
`api` and `base_url`, and when they point at different hosts (e.g. `api:
http://127.0.0.1:11434/v1` = a dead local server, `base_url:
http://192.168.2.52:11434/v1` = the live remote), the route uses the `api`
field. Verify the intended endpoint is genuinely up first (`curl /v1/models`
returns 200 and lists the model — a healthy endpoint that answers a direct curl
means the bug is in the route, not the server), then repoint the dead field with
`hermes config set providers.<name>.api <live-url>` (never hand-edit
config.yaml), and prove it with a live trivial delegation child — not config
output alone.

**A provider that has billed out is demoted permanently, not until credits come
back.** This user's standing convention: once a provider dies with 402, it does
not return to the delegation *default* slot even after the account is topped up
— it stays an explicit `option=` only, and the default remains a proven-healthy
provider (e.g. mercury). A restored default silently resurrects the exact batch
failure the demotion fixed the next time the balance dips.

**An option is a route, and a route may be a load-balanced pool — not a model.**
When `delegation.backends.model_map` points an option at a proxy (LiteLLM or
similar) rather than a provider directly, one option name can fan out across
dozens of backends, and consecutive calls on the same `option=` can return
different models. Consequences worth stating plainly to the user:

- **Do not attribute output quality to "the model" from a tier name.** Resolve
  the mapping first: `hermes config get delegation` shows the `provider` +
  `model` behind each option. If the provider is a proxy, read the proxy's own
  config for that `model_name` to see how many backends it actually spans (a
  pool of one is a pinned model; a pool of thirty is a lottery).
- **Corrupted prose is a cheap tell that a small backend answered.** A
  deliverable returning `pprox` for `≈` or `$lpha$` for `α` came from a weak
  member of a pool. Treat that as a prompt to re-derive the numbers, not as
  cosmetic noise.
- **Route by task type, not by leaderboard rank.** Coding benchmarks
  (SWE-bench, Aider, WebDev Arena, Vals) measure code generation and say
  nothing about calibrated statistical or numeric reasoning — a model that tops
  them can be confidently wrong about a t-statistic. And there is no way to
  address an arbitrary unlisted backend by benchmark rank: the tool exposes
  only the configured options.
- **Reproduce any number a cheap-tier child produced before it gates a
  decision.** A threshold or calibration you did not compute is a hypothesis. A
  vectorised re-derivation is usually seconds of work and is the only thing
  that converts "we delegated this" into "we know this".


**A failed child does not mean its work is missing.** When the child's job is a
short deterministic script, running it in the parent takes seconds and is more
reliable than re-dispatching; read what each child actually produced before
re-spawning, since several failures in one batch usually share one cause.

### Cron (scheduled jobs)

Durable scheduler — `cron/jobs.py` + `cron/scheduler.py`. Drive it via
the `cronjob` tool, the `hermes cron` CLI (`list`, `add`, `edit`,
`pause`, `resume`, `run`, `remove`), or the `/cron` slash command.

- **Schedules:** duration (`"30m"`, `"2h"`), "every" phrase
  (`"every monday 9am"`), 5-field cron (`"0 9 * * *"`), or ISO timestamp.
- **Per-job knobs:** `skills`, `model`/`provider` override, `script`
  (pre-run data collection; `no_agent=True` makes the script the whole
  job), `context_from` (chain job A's output into job B), `workdir`
  (run in a specific dir with its `AGENTS.md` / `CLAUDE.md` loaded),
  multi-platform delivery.
- **Invariants:** 3-minute hard interrupt per run, `.tick.lock` file
  prevents duplicate ticks across processes, cron sessions pass
  `skip_memory=True` by default, and cron deliveries are framed with a
  header/footer instead of being mirrored into the target gateway
  session (keeps role alternation intact).

**Audit the cron estate by cost before adding or trusting a job.** Six jobs polling the same bus,
each "only 30 seconds", is hours of agent runtime and constant `state.db` writes. Measure it:

```sql
-- runs, real failures and average wall time per job, last 24h
SELECT job_id, count(*) n,
       sum(status='failed') failed,
       avg(julianday(coalesce(finished_at,started_at))-julianday(started_at))*86400 avg_s
FROM executions WHERE started_at > datetime('now','-24 hours') GROUP BY 1 ORDER BY n DESC;
```

- **`completed` is success.** A filter of `status != 'success'` counts every completed run as a
  failure and makes a healthy estate look 100% broken. The status values here are
  `completed | failed | running`.
- **Multiply runs by duration.** `n × avg_s` is the real cost; a 10-minute job at 157 s each is
  5+ hours of agent time a day, and several such pollers are what saturate the router and the store.
- **Consolidate overlapping pollers, do not delete coverage.** When several jobs watch the same
  channel with different prompts, keep the cheapest frequent one and stretch the rest — then state
  the arithmetic (`runs/day before → after`, hours saved) so the trade is visible.
- **`WriterMutexTimeout` failures are `state.db` contention**, i.e. the scheduler fighting itself.
  The fix is fewer/shorter runs, not a bigger concurrency cap.

**A cadence change is a one-field update.** `cronjob_manage(action='update', job_id=...,
 schedule='6,26,46 * * * *')` keeps the existing prompt, skills, toolsets and delivery — verified
by reading the job back after the call. Do not resend the whole prompt (and risk truncating it)
just to change a schedule.

User docs: https://hermes-agent.nousresearch.com/docs/user-guide/features/cron

**Cron `tool_call` argument-parsing limits.** Creating a job via `tool_call`
fails with "Expecting ',' delimiter" on long prompts and on schedule values that
contain a comma (e.g. `"0 6 * * 2,5"`). Workarounds: keep prompts short, and for
recurring maintenance prefer a **`no_agent` + `script` job** (script stdout is
delivered verbatim; empty stdout sends nothing) over a long agent prompt. For a
multi-day schedule, create one job per day rather than one comma-joined cron
expression.

### Curator (skill lifecycle)

Background maintenance for agent-created skills. Tracks usage, marks
idle skills stale, archives stale ones, keeps a pre-run tar.gz backup
so nothing is lost.

- **CLI:** `hermes curator <verb>` — `status`, `usage`, `run`, `pause`,
  `resume`, `pin`, `unpin`, `archive`, `restore`, `list-archived`, `prune`,
  `backup`, `rollback`.
- **Slash:** `/curator <subcommand>` mirrors the CLI.
- **Scope:** only touches skills with `created_by: "agent"` provenance.
  Bundled + hub-installed skills are off-limits. **Never deletes** —
  max destructive action is archive. Pinned skills are exempt from
  every auto-transition and every LLM review pass.
- **Cost:** the deterministic inactivity/prune sweep runs for free. The
  aux-model "consolidate overlapping skills into umbrellas" pass is
  **off by default** — opt in with `curator.consolidate: true` or
  `hermes curator run --consolidate`. Routine background curation costs
  zero tokens.
- **Telemetry:** sidecar at `~/.hermes/skills/.usage.json` holds
  per-skill `use_count`, `view_count`, `patch_count`,
  `last_activity_at`, `state`, `pinned`.

Config: `curator.*` (`enabled`, `interval_hours`, `min_idle_hours`,
`stale_after_days`, `archive_after_days`, `backup.*`).
User docs: https://hermes-agent.nousresearch.com/docs/user-guide/features/curator

### Kanban (multi-agent work queue)

Durable SQLite board for multi-profile / multi-worker collaboration.
Users drive it via `hermes kanban <verb>`; dispatcher-spawned workers
see a focused `kanban_*` toolset gated by `HERMES_KANBAN_TASK`, and
orchestrator profiles can opt into the broader `kanban` toolset. Normal
sessions still have zero `kanban_*` schema footprint unless configured.

- **CLI verbs (common):** `init`, `create`, `list` (alias `ls`),
  `show`, `assign`, `link`, `unlink`, `comment`, `complete`, `block`,
  `unblock`, `archive`, `tail`. Less common: `watch`, `stats`, `runs`,
  `log`, `dispatch`, `daemon`, `gc`.
- **Enable kanban first — it is opt-in and disabled by default.** `hermes
  tools list` shows it disabled; `hermes tools enable kanban --platform cli`
  enables it (the valid platform list has NO `desktop` — the desktop app runs
  on the CLI core, so `cli` is the correct target). The board file is
  `~/.hermes/kanban.db`; existing sessions pick the toolset up after the
  change. Verify with `hermes tools list | grep kanban`.
- **Create cards positionally, with a body file and an idempotency key.**
  `hermes kanban create "<title>" --body-file <path> --idempotency-key <key>
  --json` — title is positional, NOT `--title`; use `--body-file` for any
  multi-line body (avoids shell quoting); `--idempotency-key` returns the
  existing card's id instead of duplicating on re-run. Verify each card with
  `hermes kanban context <id>`. Repo edits + re-push of the same board
  survive because cards are SQLite rows, not files.
- **`--priority` takes a NUMBER, and an unknown flag fails as a usage dump.**
  `--priority high` is rejected and the error is the whole `create` usage block,
  not "unknown value" — which reads like a syntax problem and hides the real
  cause. Use `--priority 3`. Likewise `--created-by` is not a flag on `create`
  (cards record `created_by: user`), so a batch that passes both fails every
  card identically. When several creates fail at once, run one minimal
  `create "probe" --triage --json` to bisect the flag set, then re-issue.
- **Pass `--triage` for backlog you do NOT want executed now.** The dispatcher
  runs inside the gateway (`kanban.dispatch_in_gateway: true`) and will claim
  ready tasks on its own. A card created without `--triage` can be picked up and
  worked by a daemon while you are still writing the surrounding report. Use
  `--triage` for "next best actions" for a human, and `--initial-status running`
  only when you are deliberately handing work to the dispatcher.
- **Worker/orchestrator toolset:** `kanban_show`, `kanban_complete`,
  `kanban_block`, `kanban_heartbeat`, `kanban_comment`, `kanban_create`,
  `kanban_link`; profiles that explicitly enable the `kanban` toolset
  outside a dispatcher-spawned task also get `kanban_list` and
  `kanban_unblock` for board routing.
- **Dispatcher** runs inside the gateway by default
  (`kanban.dispatch_in_gateway: true`) — reclaims stale claims,
  promotes ready tasks, atomically claims, spawns assigned profiles.
  Auto-blocks a task after `failure_limit` consecutive spawn failures
  (default 2; configurable via `kanban.failure_limit` or per-task
  `max_retries`).
- **Isolation:** board is the hard boundary (workers get
  `HERMES_KANBAN_BOARD` pinned in env); tenant is a soft namespace
  within a board for workspace-path + memory-key isolation.

Project-linked tasks (worktree + branch by default under a Project's primary folder, when it has one):
`references/projects-and-folders.md`.
User docs: https://hermes-agent.nousresearch.com/docs/user-guide/features/kanban
