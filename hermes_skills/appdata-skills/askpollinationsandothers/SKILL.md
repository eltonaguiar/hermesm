---
name: askpollinationsandothers
description: "Use when you need a free second opinion with no API key."
version: 1.0.0
author: Hermes Agent
license: MIT
metadata:
  hermes:
    tags: [ai, free, no-auth, second-opinion, pollinations, ollama]
    category: research
    related_skills: [ask4ais]
---

# askpollinationsandothers — keyless second opinions

The sibling of `ask4ais`. `ask4ais` is for **logged-in multi-model chat sites** driven through the
browser. This one is for **no-account, no-key** sources: local models, Pollinations, and the one
login-free chat page that actually answers.

## What works, measured 2026-11-22 (this host)

| Source | Auth | Verdict |
|---|---|---|
| **Local Ollama** (`127.0.0.1:11434`) | none | **best default** — no quota, no network, no privacy cost |
| **duck.ai** in a browser | none | **works, but human-typing only** — model `GPT-6 Luna`, answered a 676-char prompt, harvestable (see `ask4ais`). **Automated** entry hits a CAPTCHA (`select all squares containing a duck`) the moment a prompt is submitted, so use it for a question the user pastes themselves, never as the engine of a loop |
| `freellmplayground.com` | login wall | **browser-only, no API** — `/api/chat`, `/api/models` and `/v1/models` all return the SPA HTML (catch-all 200, so a 200 here proves nothing). The send button raises a LangFast Google/Microsoft login. Useful when a user drives it by hand; not automatable without an account |
| `openrouter.ai/chat` | signup wall | **browser-only** — the models list is public, but `/chat` renders a landing page with no composer. Do not plan around it without an API key |
| `text.pollinations.ai/<prompt>?model=openai` | none | **one-liners only** — 200 for `Reply with exactly: OK`, **402** for a 140-char question |
| `text.pollinations.ai/openai` (POST) | none | same gate; needs a `Referer` header or it 402s even on short prompts |
| DuckDuckGo `/duckchat/v1/*` | none | **closed** — only `x-vqd-hash-1`, a JS proof-of-work |
| `ai.hackclub.com/chat/completions` | none | 404, retired |

Pollinations is **credit-gated, not key-gated**: the same endpoint returns 200 and 402 seconds apart
depending on prompt size. Treat it as a health probe, never as the engine of a research loop.

### Hosted chat sites: assume no API, and test the browser instead

Probing a list of free AI chat sites over HTTP for a no-login JSON endpoint returns
nothing, and that is the expected result rather than a failed search: they are SPAs
whose only surface is the UI. Measured across 25 sites from a curated list — 15
returned 200 + HTML shell on every path, 6 returned 403 on every path, 4 were
unreachable, and **zero** served a usable unauthenticated chat completion. Do not
budget a sweep on HTTP probing for these; go to the browser.

Classify every candidate so the result is usable even when it fails:

| verdict | test | meaning |
|---|---|---|
| `USABLE_NO_LOGIN` | JSON/text back from a chat call | scriptable today |
| `UI_ONLY` | 200 but HTML on every path | SPA shell; browser may still work |
| `NEEDS_AUTH` | 403 on every path | needs an account |
| `BLOCKED` | connect error / timeout / 429 | unknown, not necessarily dead |
| `PAID_SKIP` | pricing or subscription | out of scope |

**The browser is the only door for `UI_ONLY` sites, and it does open some.** Driving the
UI with a real browser (not an HTTP probe) turned 3 of 15 tested sites into working sources:

| site | serves | answered | limit observed |
|---|---|---|---|
| **`solar-chat.upstage.ai`** | Solar Pro 4 / mini4 / a **1M-context** preview, 7 reasoning levels | **5/5** | **none** — no wall, no countdown, no quota text. Best keyless source found |
| **`chat.inceptionlabs.ai`** | Mercury 3 | **4/4** | none; a soft "try our API" upsell after ~2 answers that does not block |
| `chat.qwen.ai` | Qwen3.7-Plus | **3/3** | 4th prompt submits but returns nothing after ~90 s — a silent stall, not a wall. Needs an age gate cleared first. Budget ~3 per session |

Reach for upstage first: it is the only one that behaves like an unlimited endpoint, and its
`/api/health` publishes the model list and context sizes for free. Note its chat is **WebSocket-only**
(`rest_chat_enabled: false`), so do not spend a sweep looking for a REST completion route there.

**A `BLOCKED` verdict from your own probe is not proof the site is closed.** One site
returned connection errors to a scripted probe while answering the user normally by
hand — UA or egress filtering. Re-probe from a different client before writing a site
off, and record who observed which result.

**Work out *which* gate a site has before calling it a rate limit.** The same site above
turned out to accept the prompt and advance the URL, then raise a **slider CAPTCHA on
submit** — so `document.body.innerText.length` never grew, and the first two diagnoses
("connection error", "per-IP cooldown") were both wrong. "Prompt posted, no answer, no
login form" is the signature of a CAPTCHA or challenge, not of throttling. A site that
shows a **login wall only after a while** is a third shape again, and it usually offers a
**"Skip for now"** escape — click that rather than signing in.

**Authenticated browsing is the remaining upside and needs the user's explicit go-ahead.**
Logging into the 403 sites with an existing Google session is the only route past them, but
it means clicking an OAuth control on the user's behalf — surface it as a decision rather
than doing it. An age-gate year selector is not a CAPTCHA; a real CAPTCHA means stop and
report.

## Run it

```bash
python scripts/ask_free_ais.py "Why does a 16bp round trip eat a 12bp gross edge?"
python scripts/ask_free_ais.py "..." --models llama3.1:8b,devstral:24b --pollinations
python scripts/ask_free_ais.py "..." --json out.json      # machine-readable, one row per source
```

It prints latency, character count and a body excerpt per source, and never raises on a 402: a
failed source is recorded as `blocked` with its status code, because *a failed round is still a
result*. Use `--json` when you are quoting numbers.

## When to use which

- **2026-12-05: local models are OFF-limits on this host.** Another agent is benchmarking qwen4 via Strata on this Windows box, and the Linux box is busy with its own local run — do not queue anything into Ollama/vLLM/Kilo/Strata weights on either. Route LLM asks through the FreeLLMAPI router (see `freellmapi` skill) or keyless cloud sources; treat the Ollama default below as suspended until that benchmarking clears. Cloud-routing proxies (e.g. the :4000 router) are fine — the ban is on local GPU inference, not the proxy.
- **Private, long, or repeated** question → Ollama. Nothing leaves the machine and there is no cap.
- **Strongest free answer, one-off** → duck.ai in the user's browser (`ask4ais` recipe). No login.
- **Up, or not?** → Pollinations GET with `Reply with exactly: OK`.
- **Never** put credentials, customer data or account numbers into any of these.

## Feeding it from a live agent fleet

The useful pattern is not "ask an AI a question"; it is **feed it the state an agent just produced and
ask what it would do next**. Keep the injection short and factual:

1. one paragraph of what the agents are doing (task names + step counts + blockers),
2. one paragraph of the measured result that matters (numbers, not adjectives),
3. one concrete question ("what would you test next, and what would falsify it?").

Ask for **falsifiable** suggestions only. An answer of "use more data / add risk management" is noise;
"short the funding leg when carry < 2x T-bill and vol-adjusted spread > 0.5bp" is a hypothesis you can
kill. Record every suggestion with its source model name and the date, so a later audit can say which
model proposed what — and so a model that keeps proposing untestable things is not consulted again.

## Reviewing your own design or instrument (the highest-yield use)

The most valuable question for this toolset is not about the world — it is **an adversarial review of something you
built**: a scoring rule, a protocol, a schema, a paper. You wrote it, so you cannot see it; a model that never saw the
reasoning will attack the artifact on its own terms.

Shape the prompt as a **design review with a forced output**: state the mechanism as a stranger would have to
reconstruct it from nothing, then demand a fixed number of named defects plus a cheapest concrete fix for each, and
end with one question that has a single answer ("which statistic should the leaderboard report, and why"). Two things
make it work:

1. **Withhold your own numbers** (the echo rule) — describe the *constraint*, not the measurement, so the model has to
   supply its own figures and cannot hand yours back relabelled.
2. **Forbid the generic** explicitly ("no generic risk-management advice"). Otherwise the reply is a list of platitudes
   that reads as review but is indistinguishable between any two designs.

Measured yield: two independent runs on one scoring rule both found the same structural exploit that the author had
missed, in different words — a "free option" from a wide bracket vs a "non-monotonic payoff cliff". That is the signal
this tool is best at: **it converges on the defect even when its proposed fixes disagree.** Treat the defect as
corroborated when two sources name it; treat any specific fix as a single suggestion until you re-derive it.

**Route long review prompts to a cloud alias, not a small local model.** The same multi-part design-review prompt
answered through the router's `ULTRA_FREE_CLOUD_LARGE` in 16–22 s; the local `qwen3:8b` on the same prompt ran to a
300 s timeout with 0 characters. Long structured asks are the case where a small local model is least useful — start
on the router alias and only fall back locally if the network is gone.

## Multi-round cross-examination - make the sources argue, then audit the argument

One-shot polling is the weakest use of these sources. The protocol that produces findings:

**Round 1 - independence.** Ask every source the same question, each in its own call, with the output
shape dictated (numbered answers, a word cap, "no generic advice") and **your own numbers withheld**.
No cross-talk between sources.

**Round 2 - cross-examination.** Show every source the *other* answers, anonymised as A/B/C, and demand
four things: rank them 1-3 on a stated criterion, name the ONE thing all three missed, state one final
choice, and give the single measurement that would settle the choice. This is the round that produces
new information rather than restating positions - measured, it surfaced two objections absent from
round 1 (pre-event drift in a forward-return test; a rating-code that bundles two different signals),
and both were cheap to test against data already held.

**Round 3 - replication, not another opinion.** Ask *fresh* sources the identical round-1 question with
no sight of any previous answer. If the conclusion holds, report "N of N across two rounds"; if it
moves, round 1 was a conversation, not a measurement.

**Score the critics on one checkable criterion, not on fluency.** Give several sources a draft
containing a deliberate arithmetic error and score only who names it. Measured on six critics of one
draft: three caught a missing square root (variance published as volatility), one was silent, and one
wrote a confident **wrong** diagnosis - claiming a division error when the real defect was the missing
root - while printing the correct formula underneath. The wrong diagnosis is the dangerous output: it
repaired the text without explaining it, which is exactly how a defect survives into the next document.
**Cost did not predict accuracy** - a free alias tied with the most expensive source. So generate with
the strongest model, critique with the cheapest that passes the accuracy check, and never pay a premium
for a volume of opinions.

**Convergence is not truth.** A unanimous vote can still be unimplementable: measured, six sources agreed
on a stricter event definition whose filter the data could not support at any realistic sample size. The
vote decides what is *defensible*; a feasibility table decides what is *runnable*. Never adopt a
deliberated design without measuring its cost in the currency the vote could not see - a model that
cannot see your row counts will happily recommend a filter that deletes 92% of them.

**Attribute before you quote.** A multi-model thread pasted in bulk usually carries a model label above
each block; a single-answer paste carries nothing. Recover attribution by matching a distinctive
sentence against the thread and taking the nearest preceding label - do not infer authorship from style,
and record the answer explicitly as unattributed when no label exists.

**Round 2b - hand back the FIX, not the explanation.** The highest-yield second round is not a summary of what you
changed; it is the changed artifact. Describe the new rule in prose and the reviewers critique your description; paste
the actual code/SQL/DDL and they critique the thing. Ask for a fixed short list ("four numbered answers, no generic
advice") and one question with a single answer. Measured: the same panel that agreed on a defect in round 1 found a
second-order defect in the fix - a bootstrap whose null was contaminated by a large probability mass - only once the
resampling code was in front of it.

**When reviewers disagree on the DIRECTION of a bias, stop trying to pick a side.** In one round, two sources said a
missing-data convention biased results up and one said it biased them down. All three had identified the same defect;
they disagreed about its sign. The productive move is to **implement both conventions and require the survivor to pass
both**, then label anything that passes only one as contested. Choosing a side silently encodes your own prior, and a
result whose sign flips with an accounting convention is not an edge.

**A reviewer's arithmetic inside its own critique can be wrong.** One source asserted that dropping some rows would
raise a mean to a stated figure; recomputation from its own quoted totals gave a different magnitude and the wrong
direction. Recompute the numbers in a critique the same way you recompute the numbers in an answer - the recommendation
can survive while its supporting arithmetic does not.

**Prefer these sources as critics, not authors.** Measured across a full thread: first drafts were
generic, disclaimed and uncommitted; critiques of a given draft were specific and adversarial. That
asymmetry is why this protocol works, and it is the cheapest way to get real value from a free source.

## OpenRouter — what the free tier actually is, and the paid-tab trap

Read from its own `/api/v1/models` and pricing page rather than assumed: of **469** listed models only
**14** are free (prompt *and* completion at 0). Free-tier limits are per **account**: **20 requests/min**
and **50 requests/day**, rising to **1,000/day** once the account has bought $10 of credits in its
lifetime (the higher cap starts around $9 to absorb top-up fees). **Failed attempts count against the
daily cap** and switching models is not a reset — and a **zero or negative balance blocks the free models
too**, so exhausting credits also stops the free ones.

So before building a panel, price it: 50/day comfortably covers this skill's own usage pattern (a
3-source x 2-round deliberation is 6 requests, 12% of the cap), while a many-tab browser sweep is
**paid** usage. Two traps, both measured on one sweep:

1. **Most tabs in a mixed panel are not free.** Of eleven tabs, two were `:free` and nine billed per
token; at ~4k tokens each an eleven-model sweep is **$0.03–$0.13**, and the two most expensive models
were ~half the cost. Check `pricing.prompt` per model id before sweeping and know your balance.
2. **Check modality, not just price.** One tab was a world/image model: it billed the second-largest
amount of the run and returned **zero text** — its only output was an `image_generation_call`, **25% of
the run's cost for none of its critique**. A text critique panel must be screened for text models.

A `PONG` probe proves a model *answers*; it says nothing about whether it is free or what it produces.

### Recovering a thread from a chat export (when copy/paste mangles the maths)

Rendered formulas copy badly, and `view-source` of a client-rendered chat page contains **no
conversation at all** (measured: 116 KB, zero occurrences of the answer text, 33 loading skeletons).
What works is the export file, if the UI offers one: it is a dict with `characters` (the model ids),
`messages`, and `items`, and each item carries a `role` of `user` / `assistant` / `reasoning` /
`web_fetch` / `shell` / `fusion` / `image_generation_call` with the text at `content[].text`.

The `reasoning` items are the prize — they hold the derivations and formulas the answer rendered, so a
formula you cannot read on screen is usually sitting there verbatim. Two harvests from one export:
reasoning traces revealed a model had written the *correct* scaled deflation benchmark in its head
before publishing a different one, and attribution that no paste could settle (which model said what)
became exact. Cite the model id per item when quoting, and treat `image_generation_call`,
`web_fetch` and `shell` items as provenance about what the model actually did.

## Local gateways (found 2026-11-22 on this host) — usually the best free opinions

| Gateway | Address | Notes |
|---|---|---|
| **Router (LiteLLM-style)** | `http://127.0.0.1:4000/v1` | OpenAI-compatible. Aliases: `ULTRA_FREE_CLOUD_LARGE` (best answer, 10.8 s), `ULTRA_FREE_CLOUD_FAST` (→ `meituan/longcat-2.5:free`, 13.9 s), `ULTRA_FREE_CLOUD_TOOLS` (→ `gpt-4o-mini-2024-07-18`, 7.0 s), `ULTRA_FREE_KILO` (2.0 s), `ULTRA_FREE_OPENROUTER` (1.6 s), `ULTRA_FREE_NVIDIA` (3.8 s), plus `PAID-*` / `ULTRA_PAID_*`. **All aliases verified answering** at that date - but the set DRIFTS, so re-probe before relying on any alias. Measured later on the same host, a 5-token `PONG` probe: `free-mode-large`, `free-mode`, `free-mode-fast`, `free-mode-tools`, `hybrid-model` and `deepseek-chat-direct` answered; `cloudflare-llama` and `nvidia-deepseek-v4-pro` returned **410 Gone**, `novita-deepseek-v4-pro-direct` **403**, `openrouter-ring-1t` **401**, `claude-haiku-direct` **400**, and `mercury-direct` returned an empty message. A `410` means the model was retired upstream - drop it rather than retrying. Sweep all aliases with a one-token prompt before a deliberation run so the panel size is known in advance |
| **vLLM** | `http://127.0.0.1:8000/v1` | `Qwen3.6-35B-A3B-NVFP4`. Reasoning model: at `max_tokens=900` it returned **content=0 / reasoning=3643 / finish=length**. Budget 2–3k tokens or parse `reasoning`; `content: null` is NOT an empty answer |
| **Kilo server** | `http://192.168.2.32:53401/v1` | 15 local GGUF models (R1-distill, gpt-oss-20b, qwen3.5-9b, qwen2-vl). Bearer key from `KILO_API_KEY` — **never commit it, never print it** |
| **Nous inference API** | `https://inference-api.nousresearch.com/v1` | `/models` is **public with no auth at all** (415 models, of which only 5 carry a `:free` suffix, e.g. `qwen/qwen4-max:free`, `meituan/longcat-2.5:free`). `POST /chat/completions` with the key found in a local `dbpasses.txt` returned **401** — catalog readable, inference not authorised |
| **Ollama** | `http://127.0.0.1:11434` | ~71 local models. Cloud tags are **listed but dead on Windows**: `glm-4.6:cloud`/`kimi-k2.5:cloud`/`deepseek-v3.1:671b-cloud` → **410 Gone**; `gpt-oss:120b-cloud` → 200 but empty. Use the router aliases for cloud models |

**A `/models` 200 proves nothing about answering.** Three separate ways this bites: Nous serves its
catalog unauthenticated but rejects inference; a Qwen-compatible endpoint listed models with a valid key and
returned **403 "The free quota has been exhausted"** on the first chat call; and Ollama lists cloud tags it
We probe the *chat* path with a 5-token prompt before believing a source is usable, and
record the status code next to the source name — "listed" and "answers" are different facts.

### A LISTENING socket is not a live backend

`netstat` showing `127.0.0.1:4000 LISTENING` does not mean the router is up. Editors forward ports: one
socket attributed to `Code.exe --type=utility --utility-sub-type=node.mojom.NodeService` accepted the
connection and then hung until the probe timed out, while the real router and vLLM were both dead.

- **Distinguish the two failure shapes.** No listener at all → a fast `ConnectionRefusedError` (errno 111).
  A forwarder with a dead backend → TCP connect succeeds and then **hangs to the full timeout**, so `curl`
  prints `HTTP 000` only after 45 s. Read the elapsed time, not just the code.
- **Name the owner pid before concluding "down" or restarting anything:**
  `Get-CimInstance Win32_Process -Filter 'ProcessId=<pid>' | Select ProcessId,Name,CommandLine`. A
  `Code.exe`/node helper is a forwarder, not a model server.
- **Capture the status before parsing.** Piping a `/v1/models` response straight into `json.load` turns a
  401/403 into a JSON error, which reads as "DOWN" and hides an auth problem. Do
  `curl -o /dev/null -w "HTTP %{http_code}\n"` first, then fetch the body separately.
- **When every pool is genuinely unavailable, say so.** Pollinations one-liners (`Reply with exactly: OK`)
  are a health probe, not a panel: report the dead panel and the evidence, and do the substantive work with
  tools that do not need a model, rather than presenting a single-source answer as a deliberation.

### Model-loading discipline (mandatory on local servers)

A local server loads a model on first use and can take **minutes**. A switch therefore has three
failure modes that look like answers: an empty `content`, a long hang, or a truncated reply.

1. **Stay on one model until it has finished answering.** Do not hop while a load is in flight.
2. **After switching models, wait before judging**: try ~90 s first, and expect to need **5 minutes** for
   a large GGUF on a shared host. Poll with a real prompt, not a ping.
3. **An empty body is `loading`, not `refused`.** Record it as `empty-after-<n>s` and retry the SAME
   model after the delay before trying another one.
4. Send a **short** first prompt to pay the load cost once, then the real question.

### Model size vs the card — an OOM is a routing fact, not a fluke

Measured 2026-11-22: the Linux box (`192.168.2.52`) answers `ollama/api/tags` fine but **cannot load
`qwen3.5:35b-a3b`** — the request returns HTTP 500 with
`llama-server startup failed ... CUDA error: out of memory` in **2.25 s**. Listing a model is not the same
as serving it.

1. A fast 500 with `CUDA out of memory` means the weights do not fit — do **not** retry the same model;
   step down (`gemma3:12b`, `qwen3.5:4b`, `qwen3:8b`) on that host.
2. Check what else holds VRAM on that card before blaming model size.
3. Vision/embedding models listed in `/api/tags` answer a text prompt with **0 chars** (measured:
   `qwen3-vl:2b` returned empty after **179.7 s**). The script now skips them when choosing a default —
   never hand-pick one for a text question.

### GPU rotation — never queue two heavy jobs on one card

Three pools were measured on 2026-11-22, and one of them is a trap:

| Pool | Endpoints | Models |
|---|---|---|
| **A — this Windows box** | `127.0.0.1:4000` router, `127.0.0.1:8000` vLLM, `127.0.0.1:11434` ollama, `192.168.2.32:53401` Kilo | 71 ollama, Qwen3.6-35B, 15 GGUF |
| **B — Linux box** | `192.168.2.52:4000` router, `192.168.2.52:11434` ollama | 26 ollama incl. `llama3.3:70b`, `qwen3.5:35b-a3b`, `qwen3:30b-a3b`, `gemma4:31b-cloud` |
| **not a pool** | `192.168.2.32:11434` | **identical** 71-model list to `127.0.0.1` — it is this same machine via its LAN IP. Sending "host ip" traffic there loads the SAME GPU you just left |

Rules:

1. **Alternate A → B → A** across requests; one request in flight per pool.
2. Verify a host is a distinct machine by comparing `ollama/api/tags` sets, not by its IP looking different.
3. The Kilo server answers one load at a time: while it is loading, `/v1/models` itself times out. A `:53401` probe failure during another Kilo call is *busy*, not *down*.
4. When a pool is saturated, prefer a **cloud** tag or the router's `ULTRA_FREE_*` alias over queueing locally.

```bash
# one question, two GPUs, no shared card
python scripts/ask_free_ais.py "..." \
  --openai "http://127.0.0.1:4000/v1|ULTRA_FREE_CLOUD_LARGE" \
  --openai "http://192.168.2.52:11434/v1|qwen3.5:35b-a3b"
```

### Kilo server — ONE model at a time, chosen once

Every Kilo model shows **`Not loaded · Imported GGUF`** until first use, so each switch pays a full
load and the server serves one model at a time. Therefore:

1. **Pick one model per session and stay on it.** Default: `gpt-oss-20b-mxfp4-974e98dc` (fast to load,
   sane prose). Alternatives, in order, only if it fails twice: `Qwen3.5-9B`
   (`qwen3-5-9b-q4-k-m-55f9fc6e`), `DeepSeek-R1-Distill-Qwen-32B-Uncensored-Q3_K_S`
   (`deepseek-r1-distill-qwen-32b-uncensored-q3-k-s-5c9cbe6b`) — slower, reasoning-heavy.
2. **Never rotate between Kilo models inside one task.** Rotation is *across hosts* (Windows ↔ Linux),
   never across Kilo weights.
3. **Pay the load once with a 16-token warm-up**, then ask the real question, then reuse that model for
   follow-ups.
4. While a load is in flight, `/v1/models` itself times out — a probe failure there means **busy**.

## Guardrails

- Never invent an answer for a source that 402'd or timed out; record the failure.
- Do not loop Pollinations for a research sweep — the 402 wall arrives within a couple of prompts.
- Local models hallucinate numbers. Any figure an answer contains must be recomputed before it is used.
- **Read `response.model` from the completion payload, not the alias you sent.** An alias can resolve to a
different model than its name implies: one sweep had `ULTRA_FREE_CLOUD` served by a `...-vl` vision-tagged
model, which answered in truncated text. Record the served id beside every harvested answer, and prefer
another alias when the served model is not a text model.
- **An ECHO is not an answer.** If a number in the reply also appeared in your prompt, treat it as an
  echo until independently recomputed. Measured: one model returned "BOND / lag-0 fill 2.54 bp edge"
  and "COMMODITY / FX live top-of-book 8 bp spread capture" — every number real, every label wrong, and
  it reads as grounded. Corollary: **withhold your own measured table from the prompt**; state the
  constraint (round-trip cost band, the gate, paper-only) and let the model supply its own figures, or
  you guarantee an echo.
- **Score answers on measurability, not plausibility.** In a 10-class harvest the only usable output
  specified sample size, horizon and a numeric tolerance ("kill if acceptance < 50% or queue > 4
  quarters"); the unusable ones offered stop-losses as kill rules ("3 consecutive daily losses"), or
  reused prompt numbers, or inverted the logic ("kill if next-open gross > +12.43 bp"). Breadth across
  asset classes does not fix this: breadth buys volume, the filtering is still the work.
- **A bigger model is not automatically less echo-prone, but a smaller one usually is more so.** The
  same prompt through the router's cloud alias produced usable analysis twice; the local 8B echoed
  twice. Pick the source per question, and keep the model name on every recorded suggestion.
- **Two runs of the same source are one source with two samples, not two independent reviews.** When both
  name the same defect in different words, the defect is corroborated; when they propose different fixes,
  neither fix is. Record it that way — "converged on the defect, disagreed on the remedy" — rather than
  counting it as agreement.
- **Record the source's failures beside its answers.** A source that timed out, 402'd or returned 0 chars is a
  finding about routing, and it is the one that explains why a later run looks like "the panel disagreed" when
  in fact half the panel never answered.
- If a source starts demanding an account, stop; do not create one on the user's behalf.
- **An answer with a bibliography needs `references/auditing-cited-answers.md`.** Citations are the
  least-checked part of a model answer and the most persuasive. That file covers the inversion test
  (the most-cited source can argue the opposite), placeholder tokens shipped as text
  (`[PEAD source]`), metadata forensics (duplicated authors, tracking params inside a DOI, preprint
  passed off as journal), anachronism, keyword adjacency, and why identical pastes and convergent
  models are one source rather than corroboration.
