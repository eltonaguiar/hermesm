---
name: parallel-model-swarm
description: "Run N models in parallel worktrees with a usage ledger."
version: 1.0.0
author: Hermes Agent
license: MIT
platforms: [linux, macos, windows]
metadata:
  hermes:
    tags: [Orchestration, Parallel, Worktrees, Budget, Multi-Model]
    related_skills: [hermes-agent, ai-model-benchmark, grounded-citations]
---

# Parallel Model Swarm

Run several models on the same task at once — local Ollama models, free cloud tiers, paid APIs — each
in its **own git worktree and branch**, each leaving behind a planning trail, phases, QA and a final
summary, under a **concurrency/usage ledger** so a free key cannot be burned.

## When to Use

Use when the user asks to:

- "have agents run in parallel", "orchestrate some models", "try locally run ones"
- compare models on one deliverable, each producing its own artefact
- run a shared repo where multiple agents drop work into unique folders
- enforce per-provider concurrency/quota before spending tokens

Do **not** use it for a single delegated coding task (that is `delegate_task` / `claude-code` /
`codex`) or for benchmarking raw speed/context (`ai-model-benchmark`).

## The contract (enforce it, do not improvise per run)

```
agents/<agent-id>/<TASK>__WT<n>/
  00_PREREQ/PREREQ.md          capability gate — can this model actually do the task?
  01_PLAN/PLAN.md              goal, output format, phases, risks, success criteria
  02_CLARIFICATIONS/CLARIFY.md blocking questions or the backup request
  03_PHASES/phaseN_*.md        heartbeat as each phase starts
  04_QA/QA.md                  self-check + citation audit
  05_FINAL/<DELIVERABLE>.md    the work
  05_FINAL/FINAL_SUMMARY.md    goal met? blockers? clarifications?
  06_FILESCOPE/FILESCOPE.md    files written, branch, worktree, git status
  research/                    raw evidence + tool transcripts
```

- `<agent-id>` = `<model>__<provider>__<harness>` (e.g. `llama31-8b__ollama__hermes`). Never reuse an
  id across models; two agents writing the same folder defeat the isolation.
- One worktree and one branch per agent: `git worktree add -B agent/<id> ../wt-<id> main`.
- Each agent commits **only its own folder** on its own branch. Branches then merge without conflicts.
- Declare model + provider in `AGENT_CARD.md`, `PREREQ.md`, `PLAN.md`, `FILESCOPE.md` — the user
  shares these repos with other agents and needs to know who produced what.

## Procedure

### 1. Roster before code

Write `orchestrator/roster.yaml` first: `id`, `model`, `provider`, `base_url`, `api_key_env`,
`wt` number, `focus` bias, notes. Keep keys in env only. Start from `templates/roster.yaml`.

Probe model availability before committing to the roster: `GET {base}/models` (OpenAI-compatible)
or Ollama's `/api/tags`; for Ollama also `/api/show` to read the real context length and capabilities.

**Owner directive (2026-12-05):** dispatch order is **free cloud first** (pollinations, FreeLLMAPI :31415 `auto:fast`/`auto`/`auto:giant-context`), local models as fallback, paid routes last. Record this in `roster.yaml` as a comment so future runs inherit it.

### 2. Prerequisite gate before spending a token

For each agent record, in `PREREQ.md`: HTTP reachability, model present, context size, tool-calling
capability, and **browse capability**. This gate exists to stop a model from pretending to research.

- If the worker has no browser/search tool, record `can_browse: NO` and switch it to
  **digest-synthesis mode**: the orchestrator supplies a tagged evidence pack, the worker must cite
  `[S#]`, and anything else is marked `UNVERIFIED` / "not in supplied evidence".
- A backup plan belongs in `02_CLARIFICATIONS/` even when it was not needed.

### 3. Planning stage before generation

Write `PLAN.md` (goal, output format, phases, risks, success criteria) and `CLARIFY.md` **before**
calling the model. This is the alignment checkpoint: a model that would produce the wrong shape is
caught here, not after 3,000 tokens.

### 4. Budget before concurrency

Use `scripts/budget_ledger.py` (bundled). Wrap every API call in `acquire(provider, model=...,
est_tokens=...)`. Enforce per-provider `max_inflight`, `daily_calls`, `daily_tokens`; keep per-model
counters so you can see which model spent the quota.

```bash
python3 scripts/budget_ledger.py status
python3 scripts/budget_ledger.py set openrouter max_inflight=1 daily_calls=25 daily_tokens=100000
```

Free tiers: one in-flight per provider. Local: 2 is usually the ceiling that still helps (Ollama may
serialise anyway).

### 5. Run in parallel, one worktree each

`ThreadPoolExecutor(max_workers=max_parallel)`; each worker: worktree → folders → prereq → plan →
clarify → digest → call → write artefacts → QA → commit. Full lifecycle pseudocode is in
`references/swarm-harness.md`.

### 6. QA every output (do not trust headings)

Small models emit the requested headings trivially. Gate on substance:

- required headings present (cheap check, necessary not sufficient)
- ≥900 words for a reference task, ≥5 source tags
- domain-specific tokens that prove the branch was covered (e.g. `skip_duplicates`, `threshold`,
  `duplicate_of`)
- **invented-URL audit**: every URL in the answer must exist in the supplied evidence
- **extractive overlap**: share of the answer's 8-word shingles that appear verbatim in the digest.
  High (>50%) = the model copied the digest; low = it reorganised. Report it — do not dress copying
  up as synthesis.

```python
toks = re.findall(r"[a-z0-9_.:/]+", text.lower())
sh = {" ".join(toks[i:i+8]) for i in range(max(0, len(toks)-7))}
overlap = 100 * len(sh & digest_sh) / max(1, len(sh))
```

### 7. Close each branch

Commit only `agents/<id>`; push the branch if the user wants it visible; write
`ORCHESTRATION_REPORT.md` with per-agent status, QA score, overlap, invented URLs, branch/push result,
and the ledger snapshot. Never report "uploaded/pushed" from the command's exit code alone — print and
store the git result.

## Pitfalls

- **`fcntl` does not exist on Windows.** A lock built on `fcntl.flock` crashes the whole swarm before
  the first call. Use an atomic lock file (`os.open(path, O_CREAT|O_EXCL)`) with stale-lock stealing.
- **`git worktree add` is a native binary.** Pass `C:/Users/...`-style paths, not MSYS `/c/Users/...`
  paths; MSYS path conversion is off for native tools and you get "cannot change to".
- **Two interpreters may exist.** The Hermes venv python can lack `yaml`, `requests` or `playwright`
  while a system `python3` has them. Probe imports (`python3 -c "import yaml, playwright"`) and run the
  harness with the interpreter that has the deps; do not silently degrade the run.
- **Worktrees go outside the repo.** `../wt-<id>` (sibling), not a subdirectory of the repo, or nested
  worktrees confuse pathing and git status.
- **`git push` can block on credentials inside a script.** Set `GIT_TERMINAL_PROMPT=0` and a short
  timeout, then treat a non-zero exit as a reported failure — not as "probably fine".
- **Never let a non-browsing worker claim research.** The prereq gate must record `can_browse: NO`, the
  prompt must say the digest is the only source, and QA must flag uncited claims. This is the failure
  the gate exists to prevent.
- **Report extraction honestly.** With a digest, 8B models mostly copy bullets. The overlap metric and
  a citation count are the difference between an evaluation and a vanity report.
- **Cap output tokens.** Small models will happily emit max_tokens of repeated bullets; 1,200-1,600 is
  enough for a reference section.
- **A child's "pushed" is a claim about local state until the remote agrees.** A worker can commit, print a
  success line, and still never reach origin — and its worktree is then reclaimed, so the work is gone while
  the report says done. Give every child a *verifiable handle* in the brief (branch name plus the PR URL it
  must return) and check the ref yourself before repeating it:

  ```bash
  git ls-remote --heads origin "<branch>"     # empty = never pushed, whatever the child said
  gh pr view <n> --json state,headRefName      # or: the PR does not exist
  ```

  Treat a missing ref as a failed child even when its summary reads like success, and re-run that task; the
  cost of a duplicate branch is nothing next to reporting lost work as landed.
- **A child that hits its output-token ceiling returns nothing usable, however much it did.** Long prose
  deliverables are the trigger: the model spends the budget on reasoning, gets truncated mid-answer, retries,
  and the caller receives "no visible answer" after minutes of real work. Brief children to **write the
  deliverable to a file and return a short report** (branch, sha, the 3-5 facts the parent needs) instead of
  pasting the artifact into the answer — and keep per-item output small, since a wide table or full transcript
  is what usually overruns.
- **The `small`/pollinations (openai-fast) child route rejects subagent tasks in sessions with long inherited context** — the context ceiling cannot shrink enough and the task fails immediately with "grown too large to send". Do not re-dispatch the same task on that route unchanged. Instead: (a) drive the FreeLLMAPI router directly (`POST http://127.0.0.1:31415/v1/chat/completions` with `auto:fast`, `auto`, or `auto:giant-context` tiers) to complete the task yourself, or (b) use a different provider route that accepts large briefs.
- **When a child route cannot take the brief, complete the task via FreeLLMAPI direct calls** — gather inputs via terminal/SSH, feed the assembled prompt to the router, save the output to the agent's worktree folder. This avoids the Hermes subagent context ceiling entirely and is the reliable free-cloud fallback.

## Support files

- `templates/roster.yaml` — roster skeleton (local + free-cloud + paid entries).
- `scripts/budget_ledger.py` — portable inflight/daily ledger with atomic locking (no `fcntl`).
- `references/swarm-harness.md` — full lifecycle pseudocode, folder writes, QA gates, report format.
