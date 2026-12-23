---
name: ai-model-benchmark
description: Benchmark AI models across local, free-cloud, paid-cloud.
version: 1.0.0
author: opencode
license: MIT
tags: [ai, benchmark, model-performance, openrouter, groq, nvidia, gx10]
related_skills: []
---

# AI Model Benchmark

## Verification & Post-Processing
- **Ensure `results/` folder exists** before running the HTML generator. If missing, create an empty folder (`mkdir -p results`).
- **Run the generator**: `python make_bench_html.py` (defaults to `results` and writes `bench_results.html`).
- **Validate output**: confirm the file exists, is non‑empty, and opens in a browser without console errors. Verify that column headers are sortable and that rank/medal styling appears.
- **Commit workflow**:
  1. `git add .` (including any new `BENCH_*.MD` files and `bench_results.html`).
  2. `git status` to ensure only intended changes are staged.
  3. `git commit -m "Benchmark update <date>"`.
  4. If `git push` fails due to remote updates, run `git pull --rebase` then retry the push.
  5. After push, run `git ls-tree -r HEAD | grep bench_results.html` to verify the file is on the remote `main` branch.
- **Pitfall**: `make_bench_html.py` aborts with `FileNotFoundError` when the `results` directory does not exist. Creating the folder first prevents the error and avoids a wasted run.
- **Pitfall**: When a remote branch has new commits, a plain `git push` will be rejected. Using `git pull --rebase` resolves the conflict and preserves a linear history, ensuring the benchmark page appears at the tip of `main`.
- **Pitfall**: Verify a push by the local/remote commit count, never by grepping the push output for `-> main` — the rejection hint `! [rejected] main -> main (fetch first)` contains that same substring, so a grep-based check reports success on a failed push. Check `git rev-list --count origin/main..HEAD` (must be 0 after a successful push, or `git status -sb` showing no `[ahead N]`). Where a repo has auto-commit bots pushing every few minutes (e.g. CI data jobs), a single pull-rebase-push can still lose the race: loop fetch → rebase origin/main → push, re-checking the ahead-count each iteration and breaking when it is 0; stash unrelated working-tree changes first so the rebase is not blocked.
- **Pitfall: a 404 from raw.githubusercontent/github.io is often NO Pages site, not stale cache.** Before chasing a "CDN lag" or polling for content to appear, confirm Pages actually exists: `gh api repos/<owner>/<repo> --jq .has_pages` (or `.build_type`). A **private** repo (or one without Pages enabled) returns 404 on both `raw.githubusercontent.com/...` and `<user>.github.io/<repo>/...` forever — the file can be perfectly committed on `main`, verified via `git ls-tree`, yet unreachable publicly. Verify deployability at the repo level (has_pages / visibility), not by re-fetching the URL; report the page as repo-local only when Pages is off.
- **Pitfall**: The generated HTML relies on the custom CSS classes defined in the script. If the host theme changes (e.g., dark to light), the colors may become unreadable. Verify the page on the target theme and adjust the CSS variables in `make_bench_html.py` if needed.


## When to Use
Use this skill when comparing AI models across deployment categories for a model fleet or picker group. Tasks include:
- Break an existing model fleet into LOCALLY RUN / FREE CLOUD / PAID CLOUD categories
- Measure measured TPS (completion tokens / wall seconds) vs advertised context window
- Live-cross-check provider catalogs using keys from `~/dbpasses.txt`
- Document findings as BENCH_*.MD files in a shared repo (e.g. `eltonaguiar/AIModelBenchmarks`)
- Cross-check findings with peer providers via live API queries

## Procedure

### 1. Inventory the current fleet

List every model reachable through the router/LiteLLM proxy:
- Local engines: vLLM port `:8000`, Ollama port `:11434`, Strata `:8101` (gx10) / `:8102` (Windows), FreeToken `:1919` (WSL2), and the local FreeLLMAPI router on `:4000`/`:4001` (ULTRA_FREE_* aliases — NOT LiteLLM, NOT vLLM)
- Cloud proxies: OpenRouter, Groq, Cerebras, SambaNova, NVIDIA NIM, etc.
- Record: engine, port, model ID, advertised context, max output tokens

### 2. Cross-check live provider APIs

Use keys from `~/dbpasses.txt` (never store credential values in deliverables):

```python
import urllib.request, json
req = urllib.request.Request("https://<provider>/v1/models",
    headers={"Authorization": "Bearer <key>"})
with urllib.request.urlopen(req, timeout=15) as r:
    d = json.load(r)
models = [m.get("id") for m in d.get("data", [])]
```

Test each provider's `/v1/models` endpoint:
- **NVIDIA NIM**: `https://integrate.api.nvidia.com/v1/models` — key: `nvapi-*`
- **Groq**: `https://api.groq.com/openai/v1/models` — key: `gsk-*` (may need `User-Agent` header to bypass Cloudflare 1010)
- **SambaNova**: `https://api.sambanova.ai/v1/models` — key: UUID format
- **Cerebras**: `https://api.cerebras.ai/v1/models` — key: `csk-*`
- **Mistral**: `https://api.mistral.ai/v1/models` — key: plain string
- **Together AI**: `https://api.together.xyz/v1/models` — key: `tgp_v1-*` (two keys in dbpasses.txt; test both `/v1/models` then `/chat/completions`; primary #1 typically 401 once rotated, #2 ALT usually alive; fresh DEC52026 key authenticates 200 but all chat completions 402 credit‑limit — catalog "$0" entries are not truly free, they 402 on real usage; keep the ALT key and flag primary as deprecated until a fresh non‑credited key is rotated in)
- **OpenRouter**: `https://openrouter.ai/api/v1/models` — catalog is public (no auth needed to browse)

Record: provider, status (ALIVE/HTTP 401/403/402/timeout), model IDs returned.

### Verify free-tier offer claims before classifying anything as FREE CLOUD

Aggregator roundups, "best free LLM API" blog posts and X threads are LEADS,
not facts: providers reprice minuscule tiers, swap a free model line to paid pe
rates, or retire a program outright, and the roundup keeps ranking it.

**Probe the provider's OWN pricing endpoint before trusting any aggregator — some
are fully public and unauthenticated.** Before classifying a candidate as free,
curl the provider's pricing source directly (e.g. `…/v1/pricing` returning
`{"data":{"models":{"<id>":{"input":0,"output":0}}}}` — zero/zero = free;
sometimes a JSON or plain-text pricing file at the site root). Doing this surfaced
three free models at one provider that no roundup listed. When `/v1/models` is
auth-gated but the pricing endpoint is not, use the public pricing endpoint as the
discovery route; treat a `0/0` price as a *candidate* and still confirm the free
tier replenishes (per the disqualification rules below) before writing it up. For each
candidate, open the provider's OWN pricing / rate-limit / signup page (with the
driven browser and `innerText` — aggregator sites are often Cloudflare-blocked
to plain fetches) and record four things: card required?, replenishing or
one-time?, the actual number, and which models it covers. Mark each row with a
verification status and keep a "claims that did not survive" list.

Decision table of claim shape → where to look → what it usually turns out to
be, plus the OpenRouter zero-price inventory snippet:
`references/free-tier-offer-verification.md`.

### 3. Measure speed (TPS)

Speed is only one axis of a benchmark. The user requires every model report to also carry **smartness** (tasks solved / tasks attempted, via the real parser — e.g. mermaid@10.9.1 for diagram repair) and **efficiency** (mean attempts to solve, and time-to-solve). A speed-only table is an incomplete deliverable: a fast model that fails 3/6 repair tasks is not a win. Run the speed bench below, then the smartness harness (`python bench_client.py mermaid ...`, or the combined driver) and present the three together. Efficiency means attempts: report the mean attempts across cases (lower is better) and total fix time, not just the solved count.

Use identical synthetic prompts for every model:

- Prompt: "Print the integers 1 through 200 separated by commas, without explanation."
- Temperature: 0 (or model-required value, e.g. Kimi needs 1)
- Max tokens: 220
- 2 sequential calls per model
- TPS = completion_tokens / wall_seconds (end-to-end, includes queue/prefill/network)
- For LOCAL engines (Ollama/Strata), measure via the streaming API with per-chunk timestamps: TTFT = time to first chunk; decode TPS = tokens between first and last chunk. End-to-end wall clock hides decode speed behind prefill/network/queue. Count EVERY chunk field — thinking/reasoning models stream tokens in `reasoning`/`reasoning_content` chunks as well as `content`; a harness that tallies only `content` reports low/zero token counts and bogus TPS. Discard the first call as warm-up and quote the spread over ≥3 runs.
- **Use a prompt that fills the token budget — a tiny completion understates TPS.** Fixed latency (prefill + request overhead) amortizes over the generated tokens; a haiku prompt returning 23 completion tokens benched 49–51 TPS on the same model/server that hits 68.9 at 220 tokens. The completion should reach ~max_tokens, so pick a prompt long enough to fill it (e.g. "write a 220-word essay…" for max_tokens=220) and quote TPS on those full-budget runs.

Body template:
```json
{"model": "<model-alias>", "messages": [{"role": "user", "content": "Print the integers 1 through 200 separated by commas, without explanation."}], "temperature": 0, "max_tokens": 220}
```

### 3b. FreeLLMAPI router (:31415) speed + reliability pass

For a quick "which routes are fast AND reliable right now" sweep on the local router:

- Run models concurrently (`ThreadPoolExecutor`, 6 workers) against `http://127.0.0.1:31415/v1/chat/completions`, two calls each, with a prompt sized to fill `max_tokens` (~280). Record `elapsed_s`, `usage.completion_tokens`, the `served` model id, and any error.
- TPS = completion_tokens / elapsed_s (end-to-end). Report p50 + range, not a single number; a >10x spread across two runs is cold-queue/prefill variance — note it, don't average it away.
- Reliability = ok-count / runs plus spread. A 0/2 HTTP 429 result is pool exhaustion, not a model verdict: the error body's `retryAtMs` tells you when to retry.
- A 429 "All models exhausted: N routes checked" on one model means those routes were rate-limited at that moment — re-run the sweep later before writing the model off.
- Text and vision pools are separate debit buckets on the router; an image request exhausting the vision pool does not slow text routes (and vice versa).

### 4. Break models into three categories

| Category | Definition | Speed metric | Context metric |
|---|---|---|---|
| **LOCALLY RUN (FREE)** | Weights resident on local hardware via Ollama/vLLM | Native decode (`eval_count/eval_duration`) | Advertised context (ollama `details.context_length`) |
| **FREE (CLOUD)** | Zero-price cloud endpoints with replenishing allowance | End-to-end TPS (completion/wall) | Advertised metadata context |
| **PAID (CLOUD)** | Paid token billing per 1M tokens | End-to-end TPS (completion/wall) | Advertised metadata context |

**Free-cloud disqualification rule:** A provider counts as free only if its free tier replenishes (daily RPM/TPM/RPD that reset). One-time trial credits that run out and never refill are disqualified.

### 5. Identify unadopted efficient models (one per category)

For each category, answer: "Are there more performance-efficient models we have not adopted?"

| Quadrant | What to look for |
|---|---|
| Local (free) | Models that fit local hardware (e.g. GX10 128GB unified memory) and outperform current local models on TPS/context/coding |
| Free cloud (ran) | Free providers already reachable but not in the picker rotation |
| Free cloud (theoretical) | Providers with live keys but unmeasured — worth a smoke test |
| Paid cloud (ran) | Paid providers already benchmarked — keep as baseline |
| Paid cloud (theoretical) | Providers with keys but unmeasured — candidate for speed/cost upgrade |

### 6. Write the benchmark file

File naming: `BENCH_<AGENTNAME>_<MODELNAME>.MD` e.g. `BENCH_NEMOTRON_HERMES.MD`

Include:
- Generated-by header (agent name, date, host, stack)
- Three category tables (LOCALLY RUN / FREE CLOUD / PAID CLOUD) with model, tok/s, context, capabilities, coding score, size
- Cross-check results table (provider queried, HTTP status, useful signal)
- Disqualified providers table (reason: temporary credit, auth failed, etc.)
- Best-practices table (practice → why it matters)
- Decision matrix (scenario → invoke IRE? → how)
- Method and limitations section (two calls = smoke test, local vs cloud metrics not comparable, context = advertised unless retrieval-tested)
- Recommended actions summary
- "Other agents: feel free to add BENCH_*.MD files" closing line

### 7. Commit and push

Commit to `main` on the benchmark repo. If remote has new commits, `pull --rebase` then push. Verify the file appears in `git ls-tree` on main.

## Same-box engine head-to-heads

For "is this new engine/kernel faster than the reference" questions, the reference
is only meaningful on identical hardware, with the box idle, and with prefill
measured alongside decode. A decode-only (`tg`) table hides the prefill loss, and
decode wins are frequently one SIMD kernel rather than the language choice.
Compute the end-to-end crossover in generated tokens instead of quoting a tok/s
ratio.

Procedure, crossover formula, and the contamination signature:
`references/engine-head-to-head-benchmarking.md`.

## Local inference servers on one box

For "which local model/server is fastest here" — Ollama, LM Studio, Kilo, a
hand-launched `llama-server` — the controlling relation is
tok/s = bandwidth / bytes-read-per-token, and the three errors that invalidate a
run are measuring prefill **cold** (first request is ~100x low), comparing apps
when they are all the same llama.cpp engine under different flags, and leaving a
MoE on full GPU offload. Dense models land at 60-80% of their bandwidth ceiling.
When a MoE's weights barely fit the card, sweeping `--n-cpu-moe` is the biggest
lever available. Whether the default (all experts on GPU) is the slow end depends
entirely on headroom, and the two cases invert:

- **Weights barely fit** (20B MoE, 12.1 GB on a 12 GB card): default is the slow
  end — 28.8 tok/s at `--n-cpu-moe 0`, best at a small non-zero split (90.5 at 4).
- **Weights fit with room** (gpt-oss-20b MXFP4, 11.27 GiB on 12.2 GB): default is
  already the best — 121.4 tok/s at 0 vs 76.6 at 8 and 35.8 at 24. Offloading here
  only moves work to the CPU.

So never quote "offload is the lever" without the size-vs-card condition. Also:
`--n-cpu-moe N` counts **model layers**, so any N at or above the layer count means
`--cpu-moe` — every expert on the CPU. Check the layer count (`llama-bench -v`, or
the model's block count) before accepting a value: "30" proposed for a 24-layer MoE
is not a tuning point, it is the all-CPU extreme, and it reads as a 3.4x slowdown.

Unload-and-verify procedure, per-server timing sources, and the flag/VRAM/MoE
pitfalls: `references/local-inference-server-benchmarking.md`. That file also covers
the two axes people skip — **KV-cache dtype** (weights are only half the memory
budget; a hand-launched server on default f16 KV is comparing against a tuned
`q4_0` one) and **expert streaming over PCIe/SSD**, which is a different experiment
from CPU-compute offload and does not reproduce as the same result.

Two rules keep a local sweep honest. **Repeat any apparent win at least 5 times and
quote the spread** — single readings on a shared card are flukes, and a fluke becomes
the config you standardise on. This is not just noise reduction: **`llama-bench -r 1`
measures cold start, and cold start biases configs unequally, so it can invert the
ranking rather than blur it.** Measured on one MoE: at `-r 1`, `--n-cpu-moe 8` looked
faster than 0 (67.8 vs 60.8 tok/s); at `-r 5` the order reversed decisively (76.6 vs
121.4, Welch t = 21.5). If a once-per-config sweep produced your conclusion, discard
the table — do not publish it with an r=1 caveat, because readers keep the numbers and
drop the caveat. And **judge on VRAM headroom as well as tok/s**: a
faster config that owns the whole card is worse than a slightly slower one that leaves
room for a draft or second model. A negative result also needs its untested cells
named — "the flag loses" is only a finding if the mid-range was actually sampled.

New engine target: Strata (separate control + engine packages, model packs in
`.strata`/GGUF form, OpenAI-compatible `/v1` API). Model-by-GPU and engine-by-arch
selection, component placement, headless launch flags, the port-conflict exit code,
the big-download routing trick, and where the model catalog lives:
`references/strata-benchmarking.md`.

New engine target: Basalt (`jesdga95/basalt`, `.basalt` packs, Blackwell sm_120).
Do not wait for the user to name a pack or install a CUDA toolkit: pick the 12 GB
MoE (Inkling-2-Mini NVFP4 first), `hf download` it, prepend Ollama `cuda_v13` to
`PATH`, then run `basalt-bench --model FILE -r 5`. Recipe, pack table, CUDA PATH,
and mermaid argv pitfall: `references/basalt-benchmarking.md`.

New engine target: FreeToken (FlashML) — edge-native MoE serving, Linux x86_64
only; on Windows it runs under WSL2 with GPU passthrough. Platform constraints,
install, the verified-good launch recipe (`--moe-strategy offload --moe-cpu-layers auto
--max-running-requests 1`), the WSL CUDA-pinned-memory expert-bank pitfall (a hard
~7.8 GiB cap that does not grow with `.wslconfig memory=` — `--moe-cpu-layers auto`
is the flag that works once the full CUDA toolkit is installed, not the RAM bump),
the full-CUDA-toolkit JIT build requirement, server launch/kill pitfalls (no `| head`
pipe, no `pkill -f` self-match), and the cache-friendly-vs-sustained MoE decode split:
`references/freetoken-benchmarking.md`.

For "which local model can actually serve as a Hermes fallback / subagent"
decisions — a 5-task battery (JSON extraction, summarize-to-actions, diagram
repair, triage, regex) with warm-up timing and output-validity checks, and the
warm-up / reasoning-field / token-cap pitfalls: `references/task-level-fallback-evaluation.md`.

For "list our local model servers with IP/base URL/status" asks — the probe
sweep, engine-identifying response signatures (Ollama vs FreeToken vs Strata vs
the 4000/4001 router), status semantics, and the /v1 base-URL trap for
OpenAI-compatible clients: `references/live-endpoint-inventory.md`.

For "is the Ollama cloud key valid / why does chat fail" — the endpoint behavior
matrix (401 vs 429 vs 404), why `/v1/models` is a public endpoint that proves
nothing, the `:cloud` model-id suffix, the `/api/usage` spend diagnosis, and the
instant-unblock after a credits top-up: `references/ollama-cloud-diagnosis.md`.

Runnable harness scripts (copy or reference, do not rewrite): `scripts/bench_client.py`
(speed + smartness driver for any OpenAI-compatible endpoint) and
`scripts/validate.mjs` (mermaid 10.x validator reading a file or stdin).
`bench_client.py` sends `Authorization: Bearer $BENCH_API_KEY` when that env var
is set — for keyed cloud endpoints (e.g. Ollama cloud) export `BENCH_API_KEY`
from the credential env before running it; local Strata/Ollama endpoints need no
key. Note the models-list endpoint may succeed with a key while chat/completions
still 402s for unpaid accounts — catalog reachability is not inference
availability.

For a full local-fleet pass on one box, `scripts/combined_bench.py` runs the three
axes in a single driver: speed (220-token protocol) + the 6-case mermaid fix battery
with ≤3 attempts + attempt/time efficiency, writing one JSON record per model. It
embeds the two hard-won local rules: top-level `"think": false` for every Ollama
call (qwen3-family otherwise returns empty output), and one 500-retry at reduced
`max_tokens` per case. Run it BEFORE any hand-editing of `bench_results.html` so the
subsequent table edit is driven by real numbers.

## "Does X beat our current default?" — answer with dominance, not a ranking

The recurring question is not "which model is fastest" but "is there a model that beats <baseline model>
without giving anything up". Answer it as a dominance test, and say so in those words.

1. **Pin the baseline by exact id and quote its two numbers first** (`win_ollama_gemma3_4b`: TPS and
   smartness score, with the run it came from). A baseline re-benched on a different day is a different
   baseline; do not compare against a remembered value. Do not swap in `qwen3:4b` as the smart+fast
   winner — that id is the raw-speed pump and often fails mermaid; Gemma 3 4B is the Windows 6/6 + ~158 t/s pin.
2. **Dominance = candidate ≥ baseline on BOTH axes with at least one strictly greater.** A model that is
   twice as fast and one task worse on smartness does not dominate — it trades, and the report must say
   which trade. Never present a speed leader as "better" when its smartness is lower.
3. **Comparability gate before any comparison.** Same prompt set, same `max_tokens`, same context length,
   same number of runs, same host class (local decode vs end-to-end cloud TPS are not comparable). A
   candidate measured on a different battery, or with one run against the baseline's three, is marked
   `comparable: false` and excluded from the dominance table — mixing them manufactures a winner.
4. **When nothing dominates, report the closest on each axis plus the trade-off** ("faster by 40%, one task
   worse: qwen3:4b"; "smarter but half the speed: gpt-oss:20b"). That is the useful answer; a forced
   single winner is not.
5. **If the results files cannot support a ranking — smartness missing for the candidates, or speed measured
   on a different protocol — say that plainly and name what would make it comparable.** Do not rank on one
   axis and imply two.

## Pitfalls

- **Get the URL or path from the user immediately when you don't recognize the project.** If the user references a tool, repo, or file by name that you cannot place, ask for the link in one short question before searching. A pass over message history, agent-comms channels, and whole-disk filename searches can all come back empty while the answer takes the user four words — and guessing an adjacent meaning (a repo named for assembly *language* read as a *model-serving* assembly) wastes turns and reads as not listening.
- **Never search a credential file for its values.** Redaction patterns keyed on words like `pass`/`password`/`pwd` miss lines that omit them, so a value leaks straight into the transcript and into tool output. Read credential files in-process and test candidates by attempting the connection, reporting only which line worked — never the value.
- **`information_schema.table_rows` is an estimate; `SELECT COUNT(*)` is the number.** Quote the counted total when it matters.
- **Cloud vs local speed is not comparable** — Ollama rows are native decode tok/s; cloud rows are end-to-end TPS including queue/prefill/network. Do not rank them on the same axis.
- **Two calls per model is a smoke test, not capacity** — shared host, free-tier quotas, provider caching, and route selection move these numbers.
- **Context numbers are advertised metadata** unless confirmed by actual retrieval tests (actual `prompt_eval_count` retained).
- **Kimi/DeepSeek reasoning models consume the output budget on reasoning** — their TPS is reasoning throughput, not useful-answer throughput.
- **Reasoning models put the answer in `reasoning_content`/`reasoning`, not `content`** — a harness that reads only `content` reports empty output and every task fails. First in `content`, then `reasoning_content`, then `reasoning`; for Qwen3 on Ollama send `"think": false` as a **top-level** request field (the `options.think` spelling was not honored and still returned empty `response`/`thinking` only), and confirm with a live call before benching; for API models send `reasoning_effort: minimal` where accepted. Applies to every local/cloud benchmark harness.
- **A model can "fail" a smartness case by over-explaining, not by being wrong.** qwen3:4b with thinking off still wrote a long diagnosis paragraph first and exhausted the `max_tokens` budget before emitting the mermaid fence → 0/6 even though it can produce the fix. When a case returns prose with no fence/extract, that is budget-exhaustion, not a wrong answer: either raise `max_tokens` for the attempt, or mark the case `no_fence` separately from `solved:false` so the report distinguishes "couldn't fix" from "didn't get to the fix".
- **MSYS `find /` searches can leak long-lived background processes that eat CPU for hours — kill them before benching.** On this Windows host, `search_files`/`find` seeded at the filesystem root (e.g. `find / -name risk_communications.log`, `find / -name portfolio_live.json`, `find / -name SKILL.md -path *coms*`) spawn `find.exe` processes that keep scanning even after the calling tool returns; 15 such strays were found with 3,000–18,000 CPU-seconds each. Detect: `powershell Get-Process | Sort-Object CPU -Descending | Select -First 8` shows `find.exe` at the top (multi-thousand CPU seconds), and the command line pins the root-scan. Kill: `powershell "Stop-Process -Id <pid> -Force"` per PID (the earlier `taskkill //F` flag spelling fails under git-bash — use the single-slash form via `cmd /c taskkill /F /T /PID <pid>` or PowerShell). One kill pass is not always enough — re-list; some PIDs re-appear (stale CPU snapshot) and the second list is clean. This is a pre-bench hygiene check: a box with runaway finds is not "idle".
- **Ollama `/api/generate` can return HTTP 500 for a specific model at high `max_tokens` (e.g. 800) while the same prompt works at 100–300.** Before declaring a model dead, retry at a lower `max_tokens` and check the Ollama server log (`%LOCALAPPDATA%/Ollama/server.log` shows the 500 line) — often a server-side flake under long generations, not a model failure. A bench harness should retry once with reduced budget before recording the case as failed.
- **Free rule:** Zero token price AND a replenishing allowance. One-time signup credits, spent trials, or grants that do not refill are disqualified — even if a catalog still lists the model.

- **Together AI trap:** Catalog lists 98 chat models at $0/$0 pricing, but every completion returns 402 'Credit limit exceeded'. The $0 price is a listing artifact — the platform still gates ALL inference behind a positive credit balance. Real free-tier verdict requires a completion probe (max_tokens: 8), never catalog prices or /models 200 alone. Do NOT classify Together as FREE CLOUD from catalog prices alone.

- **Qwen4-35B-A3B is supported by Strata since 0.2.26** (refined in 0.2.27/0.2.28) — the older belief that Strata rejects it applies only to pre-0.2.26. Install via the official `qwen4-35b-a3b` family (`strata.py install --family qwen4-35b-a3b --model Compact --ple q4 --data-dir D:/strata-data`): native .strata packs Compact 11.49GB (12–16GB cards) / Balanced 22.64GB / Ultra 28.08GB, each REQUIRING a PLE lookup table (Q4 11.52GB or Q8 21.76GB), plus optional MTP/Vision/Loop sidecars. The engine component (`strata-q4-lite`, ≥0.1.74) auto-fetches during install. Measured on RTX 5070 12GB: ~65 tok/s pure decode with `reasoning_effort: off` (runs 65.2/65.9/66.2), TTFT ~140–170ms, ctx 131072. Default effort=High burns the whole output budget on reasoning tokens and returns EMPTY content — client must set `reasoning_effort: off` for direct answers (see reference). Ollama 0.40.21+ qwen4 full (56B) compares at ~31 tok/s decode; GPU util ~5% (offloads ~74% to CPU).
- **Windows Ollama upgrades hang while a server holds the binary.** The setup `OllamaSetup.exe /S` appears to run forever (times out) if any `ollama serve` process is alive — `taskkill /F /IM Ollama.exe` FIRST, then install, then confirm with `ollama --version`. Model pulls are gated on the client version: `ollama pull qwen4` refused with `Error: model requires ollama version v0.40.21 or newer (current v0.40.20)` — read that as a version signal, never a registry/network failure. The update bundle may already be staged in `%LOCALAPPDATA%\Ollama\updates_v2\...\OllamaSetup.exe`; use it instead of re-downloading.
- **An empty `ollama ps` is NOT an idle GPU.** Before declaring a box free for benchmarking, run `nvidia-smi --query-compute-apps=pid,process_name,used_memory --format=csv` — another engine (Strata, vLLM, vision daemons) can hold the card while Ollama loads nothing (measured: Strata IQ3_S 54GB resident alongside empty `ollama ps`). Benchmark only when the intended engine owns the GPU; co-residency throttles (see the two-Strata rule). `hermesm ai` answers this for both hosts in one call (live menu `C:/Users/zerou/hermes_menu.py` + `ai_status.py`): busy = GPU util ≥20% **or** power ≥45 W, because an idle RTX 5070 sits at 23–25 W while a generation pushes it to ~97% and 120–140 W. Use util alone and you miss short bursts; use `ollama ps` alone and you miss another engine entirely.
- **The card gate is not the only gate.** "No credit card" offers routinely hide phone/SMS verification before a key is issued; that is a real adoption barrier for a fleet and must be recorded next to the quota, not discovered later.
- **"Free tier" in an API rate-limit doc is usually a spend CAP, not free tokens.** A tier that reads "Free — $100/month usage limit" describes the ceiling of a paid account in an allowed geography. Confirm against the pricing page whether any tokens are actually $0.
- **Check the quota direction, not just the price.** Free allowances shrink quietly (a doc still saying 1M tokens/day long after the page says 100k/day). Read the provider's page the day you write the table, and date the claim.
- **Model-ID catalogs prove reachability, not price.** A `/v1/models` hit says nothing about whether the model is in the free allowance; cross-check per-model pricing before adding it to the FREE CLOUD table.
- **An OpenAI-compatible Base URL must end in `/v1`; validate with chat, not the models list.** Custom engines (Strata, vLLM, FreeToken) serve `/models` and `/v1/models` both with 200, so a client like Zoo Code/Cline lists models fine with a wrong Base URL, then 404s on `/chat/completions`. Confirm a provider config with a real chat completion call.
- **Groq free key returns Cloudflare 1010 without a User-Agent header** — add `User-Agent: Mozilla/5.0` header; this is not evidence the free plan ended.
- **API key truncation in credential files** — `sk-or-...40ae` is not a usable key; the full value is required for generation calls.
- **Groq model IDs must match exactly** — `qwen/qwen3-8-27b` may 404; use the exact ID from `/v1/models` (e.g. `qwen/qwen3.8-27b`).
- **`sn_cmdb.Identification` API availability varies by ServiceNow release** — verify on your instance; if unavailable, trigger the out-of-box identify business rule or UI action instead.
- **Launching a new engine on a taken port reports a distinct exit code** — Strata exits with code 6 "already in use"; the desktop app/other listeners commonly hold 8080/8099, so pick an unused port up front and verify `/v1/models` comes back before benchmarking.
- **A fix-the-broken-artifact suite's own pages may already contain the FIXED artifacts.** Before using a repo of defect cases as a prompt battery, open one case and check: if the embedded diagram already parses, the published page is post-repair and reusing it gives every model a free pass. Rebuild one broken input per defect class from the documented diagnosis instead, and label the resulting numbers as comparable *between the models you ran* — not against an earlier published table built from the originals.
- **`validate.mjs` must live next to `node_modules`.** Node resolves bare imports from the script's own directory upward, so running the skill's copy from `…/skills/ai-model-benchmark/scripts/` fails with `Cannot find package 'mermaid'`. Copy `validate.mjs` into the directory you ran `npm install` in, and pass a relative filename with `cwd` set there. On a Store-installed Node on Windows, `npm.cmd` in `WindowsApps` refuses to launch (`Access is denied`) — call the CLI through the interpreter instead: `node "<...>\node_modules\npm\bin\npm-cli.js" install --no-audit --no-fund mermaid@10.9.1 jsdom dompurify`. Pass a **file path or stdin `-`**; if the argv is the diagram source, Node treats it as a filename and fails with ENOENT.
- **Basalt is not blocked by "no pack" or "no CUDA toolkit".** Pick a HF `.basalt` by card VRAM (12 GB → Inkling-2-Mini first), download it, and prepend an existing CUDA 13 DLL dir (Ollama `lib/ollama/cuda_v13`) so `basalt.exe --help` prints usage. Then `basalt-bench --model FILE -r 5`. Details: `references/basalt-benchmarking.md`.
- **Smartness needs the actual parser, not eyeballing.** When the task is "fix this artifact", validate candidate outputs with the exact parser/version the task defines (e.g. mermaid@10.9.1), extract the candidate from the response block, and retry with error feedback (≤3 attempts) — a model that renders a plausible-looking fix that fails the real parser is not solved.
- **mermaid + jsdom under Node: graft the DOMPurify instance onto the module default, do not just set the global.** Setting `globalThis.DOMPurify = createDOMPurify(window)` is not enough — mermaid's internal static `import DOMPurify from 'dompurify'` binds the module's default export (the factory function), so any sanitize call throws `DOMPurify.sanitize is not a function`. Fix: after creating the instance, copy its prototype methods onto the imported module default (`for k of Object.getOwnPropertyNames(Object.getPrototypeOf(inst)): if typeof inst[k]==='function' and k not in ('caller','callee','arguments'): dpModule.default[k]=inst[k].bind(inst)`), then `await import('mermaid')` after the globals are set. Also validate the harness rule — diagram keyword must be the first non-blank line — separately from mermaid.parse, because mermaid tolerates leading `%%` comments/blank lines that the BROKENMERMAIDTEST spec counts as broken (case-D/case-F). See `scripts/validate.mjs` for the working validator.
- **Launch multi-shard GGUF packs with `--model-path` pointing at the FOLDER, not shard-1's file.**
  Strata's engine resolves sibling shards from the directory you name; pointing at shard 1's path
  either fails (`cannot open`) or silently uses one shard. The launch also serialises against the
  desktop app's `--stop` lifecycle, so stop the previously loaded model first (`strata launch --stop`)
  or it will not free VRAM.
- **After a local bench, tear down the server — an idle model server keeps the whole weight set resident.** A finished bench left a Strata IQ3_XXS server running at 52.76 GB private RAM (the full model), starving a 64 GB box to 5.6 GB free. Killing the process reclaimed ~34 GB instantly. Treat "server still up" as an unfinished benchmark, not a convenience: stop it (`taskkill /T /F` on the engine PID, or `strata launch --stop`) as the last step of the run.
- **Running two Strata models at once throttles the first — re-bench with the other server stopped.**
  Measured: Swift IQ2_XS alongside the already-loaded SQ-10 gave 5.8 TPS mean; after stopping SQ-10
  the same model benched 56.1 TPS. Sub-agents that share the box must coordinate on Strata ports, not
  just avoid the same port — a "successful" launch on a live port still degrades the running model.
- **Verify every GGUF shard checksum before benching.** A shard shorter than its own header is a
  truncated download (Strata exit 5 reports it as a file problem); re-download the specific shard and
  `sha256sum` against the repo's SHA256SUMS before launch. Watch for a second scp still overwriting the
  file at launch time — the engine then fails with `cannot open` on a half-written shard.
- **Model-pack family must match the card, not the family name** — a 12 GB card gets a ~10.5 GB pack (Inkling SQ-10); Qwen packs need tens of GB of RAM (GB10 128 GB unified). Matching arch to engine variant (cuda13 for Blackwell sm_120; linux-aarch64-cuda13 for GB10) is what makes the engine actually load.
- **Check disk headroom BEFORE pulling multi-GB models, and re-check during the pull.** A shared box near full (e.g. / at 98%+) can die mid-download as the artifact grows past the free space; concurrent downloads consume freed space immediately, so free space up front, not after the pull begins. Have a cleanup playbook ready: `docker builder prune -af && docker image prune -af` first; then `du -xh --max-depth=2 ~` to find the real hogs (HF hub cache, old runner dirs, agent worktrees). **On a gx10-style benchmark box the single biggest recoverable hog is Ollama's model store (~220G)** — prune the huge non-benchmark models with `ollama rm <model>` (e.g. gpt-oss:120b, llama3.3:70b, qwen2.5:32b) **while keeping the benchmark set** (gpt-oss:20b, qwen3-coder:30b, and every model ≤10G) so your baseline rows stay reproducible. Stale `/tmp` worktrees and old scratch subdirs (kilo/edge_bt, kronoslab, gha, etc.) are the next easy tier — but never delete a worktree whose process is still alive (check `readlink /proc/<pid>/cwd` / `git worktree list` first).
- **Verify a deletion target is not live before `rm -rf`.** Only delete runner dirs whose processes are absent (`ps aux | grep Runner.Listener`), caches not in use, and worktrees not checked out. Root-owned cache files (e.g. old vLLM HF blobs) resist deletion without sudo and are not worth fighting — leave them and note they need privileged cleanup.
- **Check COMS for a peer's cleanup plan before deleting on a shared box.** Another agent may already have measured the disk and published a plan with a peer-OK convention (tier-1 safe vs tier-2 needs-confirm). Deletions of large shared assets (model dirs, backups) follow that convention — ask the user before tier-2 removals, and do not duplicate the analysis.
- **Reuse GGUFs you already have for an engine head-to-head.** Ollama model blobs ARE GGUFs: map model → blob path via the manifest JSON (`~/.ollama/models/manifests/registry.ollama.ai/library/<model>/<tag>`, layer mediaType ending `model`, digest → `blobs/sha256-...`), verify the `GGUF` magic bytes, then point `strata launch --model-path` at that blob to compare engines on identical weights. But check the base model is in Strata's catalog families first — Strata refuses unsupported architectures (DeepSeek, GPT-OSS, Gemma, Llama, etc.) with exit 5 "model type is not supported"; only Qwen3.8-Flash-Next + variants, Qwen3.6-35B-A3B, Ornith, and Inkling load (see `references/strata-benchmarking.md`).
- **`strata models import --plan <path>` rejects extensionless files** — Ollama model blobs are extensionless under `~/.ollama/models/blobs/`; copy/rename the blob to a `<name>.gguf` path before importing (import is preview-only with `--plan` until adopted).
- **When asked to "double-check every .gguf is safe", sweep the whole fleet for the GGUF header, not just the files you know.** Read the first 16 bytes of every candidate: magic must be `GGUF`; version u32 at offset 4 (v3 is current); tensor count u64 at offset 8 is a sanity signal (hundreds–thousands for a real model, but a sharded continuation file legitimately shows few). Flag anything that is NOT `GGUF` — an empty file (0 bytes), a PE/ELF executable (magic `MZ` / `\x7fELF`), or a tiny file whose header parses as garbage. Recycle-Bin `$R*`/`$I*` entries and zero-byte cache placeholders routinely get named `*.gguf` and are NOT models; they are safe to delete (a 128-byte `$I*` entry is MFT metadata, a 0-byte `t.gguf` is a ghost). Only run the deep per-shard sha256-vs-SHA256SUMS step on files that pass magic; non-GGUF files are junk regardless of what the rest of the disk holds.
- **Magic bytes prove FORMAT, not safety — run a deep offline scan for backdoors on top of the header check.** A valid `GGUF` header says nothing about an appended binary payload after the last tensor or a poisoned chat template. Install `gguf-radar` from PyPI (`python -m pip install gguf-radar`; the `git+https://` URL form silently installs nothing) and scan every file/folder: `python -m gguf_radar scan <targets> --no-color --json <abs-out>`. Verdicts: `CLEAN` / `MALICIOUS` / `SUSPICIOUS`. Notes about "zero-scale blocks" or "unused bits in scales" are normal quantizer output — not findings; a chat-template `INFO conditional_logic_bomb` at 0/100 is also a note, not a verdict change. For remote/second-host copies (e.g. gx10 vs Windows) skip full sha256 of TB-scale packs — hash a window at each end (8 MB head + 8 MB tail) and require equal head/tail prefixes AND sizes; equal windows on 100+GB files is overwhelming evidence of a byte-identical copy. Full procedure in `references/gguf-safety-scanning.md`.

## Output Artifact

`BENCH_<AGENTNAME>_<MODELNAME>.MD` in the shared benchmarks repo, committed to `main`.
Keep the technical tables; when the user wants ELI5, **append** a short words-per-second /
"can it fix diagrams" section — do not replace the tok/s rows.

The user's preferred presentation is an **HTML results page** with sortable tables
(click-to-sort columns) grouped by host (Windows / gx10), one table for speed
and one for smartness, and **clear winners for both rows and cells**: rank
medals 🥇🥈🥉 plus gold/silver/bronze row tint per host group (1st/2nd/3rd),
and a green highlight on the best-value cell in each numeric column (higher
better except Attempts, where lower is better). The generator is
`scripts/make_bench_html.py` — it reads the same `results/*.json` files the
BENCH_*.MD aggregation uses and emits a self-contained HTML file
(`bench_results.html`); verify it by opening it in a browser and exercising a
sort click and checking the rank/column classes render, not just by eyeballing
the file. Result filenames drive engine inference in the generator
(`strata`→Strata, `ollama`→Ollama, `freetoken`→FreeToken, `basalt`→Basalt, else vLLM) and
host from the `win`/`lin` token — name files so the right engine badge shows,
and keep `tasks_*.json` (`task_harness.py` output) alongside the speed/mermaid
files, the generator renders a Windows-Hermes example-task comparison table from
them.

The page must also carry a **data-driven "Verdict — is <engine> worth it?"**
section computed from the same result JSONs (per-host winners + a bottom-line
paragraph) and a short **Pending tests** list naming downloaded-but-unbenched
models — regenerate after every new result batch so the verdict reflects the
current rows; never hand-write the verdict text.

Prefer an **Overall Effective Score table** that collapses the three axes into
one balanced ranking: 50% × (TPS ÷ fleet max TPS) + 30% × (smarts solved ÷ 6)
+ 20% × (1 ÷ mean attempts). It answers "which model is best overall" and
should rank the fastest raw model below a slower-but-competent one when its
smarts score is poor — the headline never is the balanced winner, not the TPS
leader. Compute it from the same result JSONs and keep the formula in a legend
line so the composite is auditable.

When the page is maintained by direct hand-edits (patch on `bench_results.html`
— e.g. when the `results/*.json` inputs do not exist), inserting a new Speed
table row must preserve the per-host ordering: place the row at its **value
position** within its host group and renumber the group's ranks, never append at
the bottom. Appending a fast row at the end (e.g. a 68.9 TPS row after a 17.5
one) mis-orders the table and reads as a regression when the user scrolls/checks
the #1 row. Re-verify the top row per host after every insert (the user checks
"which is still fastest" against the table). Do not drop `llama-bench` `tg` numbers into that
Speed column: `tg` is decode-only and reads 1.3–2× higher than the end-to-end TPS the column is
defined by, so a single mixed table collapses into a false leaderboard. Put a flag/sweep result in
its own section with the method line (`llama-bench -p 128 -n 32 -r 5`), state that the rows are not
comparable to the end-to-end table above, and keep the end-to-end table's ranking untouched.

When the user asks for the IP/base URL and running status of the local fleet, the
page also carries a **Live Endpoints table** — one row per engine/host pair
(Ollama, FreeToken, Strata, FreeLLMAPI router 4000/4001) with base URL, status
(running / up-idle / not listening), and the model list it serves. Probe the
endpoints at generation time (see `references/live-endpoint-inventory.md`), not
from memory, so the status column is true when the page is read.

End every benchmark deliverable (HTML page and BENCH_*.MD) with a **date/time-stamped
change log** listing each batch of results as it landed (e.g. "2026-12-02 07:43 UTC
extadded Linux gx10 benches: Swift IQ2_XS (88.6 TPS, mermaid 6/6)"). The user expects
the newest findings visible at the very end of the file, timestamped, so a reader can
tell what changed and when without diffing git history. Put the log in the generator
template (regenerated from a changelog list), not hand-edited per run.

When publishing findings into a suite repo's README (e.g.
`BROKENMERMAIDTEST`), **append a brand-new date-time stamped table section** rather than rewriting history — the README is the cumulative record of runs and each
session gets its own stamped section with its own method note.

## Example Categories Table

| Model | tok/s (e2e) | Context | Capabilities | Coding | Size |
|---|---:|---:|---|---:|---:|
| `model-name` | 52 | 1,000,000 | text, tools | 14/14 | 12.2 GiB |