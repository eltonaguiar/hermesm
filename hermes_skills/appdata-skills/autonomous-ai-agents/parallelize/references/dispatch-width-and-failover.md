# Width, failover, and pool hygiene — measured 2026-12-07

All numbers below come from `multi_dispatch_v3.py` against the local FreeLLMAPI router
(`127.0.0.1:31415`), with a unique nonce in every prompt so `response_cache` cannot serve a
fake success, and after a forced tool-call probe rebuilt the pool.

## The matrix

| cell | served | wall | hops | distinct models |
|---|---|---|---|---|
| w5, failover 6 | 5/5 | 4.9 s | 5 | 5 |
| w10, failover 1 | 8/10 | 13.2 s | 10 | 10 |
| w10, failover 6 | 10/10 | 7.9 s | 10 | 10 |
| w10, failover 6, stagger 10 s | 10/10 | 100.0 s | 12 | 12 |
| w20, failover 6 | 20/20 | 112-249 s | 24-28 | 24-28 |

Three conclusions:

1. **Failover depth is the mechanism.** Identical width, failover 1 gave 8/10; failover 6 gave 10/10.
2. **Staggering is cost, not a fix.** It turned 7.9 s into 100 s and changed no result.
3. **20-wide is reachable.** The earlier 17/20 figure was measured without per-call failover, so quoting
   it as a ceiling was wrong.

Wall time at w20 is dominated by the slowest single hop (112 s in one run, 249 s in another, same
width) — so measure delivery, not wall time, when judging a wave.

### A width guard can refuse a wave that the fleet would actually serve

`tools/wave_guard.py` approves at most one route per distinct quota domain, so a 10-route plan collapses
to however many *domains* it really has: observed `requested 10 | approved 6 | domains 6 | REFUSE`, with
four routes refused as recently-seen `out_of_credits/forbidden` and one collapse because two option names
resolved to the same upstream (`xkiro cohere/command-r7b-12-2024 == cohere`). The refusals are arithmetic,
not capacity: with `--force` the same set probed 10, went live 9, and yielded 8 domains.

- When the guard refuses, reconcile the DOMAIN count, not the wave size. Two options on one upstream are
  one domain, and a route with a recent 402/403 stays refused until it succeeds or `--force` re-probes it.
- A clean probe writing **0 cooldown rows** is the proof the guard and pacer are honest; the same shape of
  probe wrote 159 / 236 / 285 rows earlier in the day when the table was dirty.

## Choosing the model for each child (do this before sizing a wave)

A child with no `option` inherits `delegation.backends.model_map.default`. When that default is a single
pinned provider, every child in the wave lands on the same account and the same rate limit — a five-way
fan-out becomes five retries of one 429, and a wave that "failed" tells you nothing about the fleet.

1. **Read the default first.** `delegation.backends.model_map.default` in `config.yaml`, then resolve that
   option to its provider+model. If it is a single provider, change it to a failover route
   (`auto:reliable` style) or pass options explicitly. Both, ideally.
2. **Pass `option` per task, distinct across children.** That is what makes a wave attributable: thirteen
   children on thirteen routes can be reported as thirteen distinct models. Two routes that both resolve
   to the same upstream model do not count as distinct.
3. **Pool routing and attribution are in tension.** A failover route removes the single point of failure
   but the router picks the served model at request time, so "child N ran on model X" stops being provable.
   Pin per task when you need the model as evidence; use the pool route when you only need delivery.
4. **Verify every option's target exists before dispatching.** A stale option that names a
   vendor-disabled model fails each child that lands on it with HTTP 404, and the error names the
   *model*, not the option — so the fix is to repoint the option, not to blame the router. Repointing is
   a one-line config edit; leaving it means the next fan-out loses children for the same reason.

Two dead children in one wave is the signature of unaudited options, not a flaky provider.

**Make every child state the model it actually ran as**, in its final answer. A child that cannot name its
model did not run where you think it did, and the failure becomes undiagnosable after the fact. With
pinned options this is a cheap assertion; with a pool route it is the only way to learn what the router
chose.

Before re-issuing an identical wave, name which class of failure you hit (oversized input, dead option,
context floor, dry pool, caller holding stale ids, provider-side 400). Re-sending the same shape reproduces
the same failure, and the second failure reads as "the fleet is broken" when it is one field in one config
line.

A **400 `Invalid request body` from a named upstream adapter** (`bazaarlink/...`, `provider_bad_request`) is
a fifth class distinct from 429 and 404: the route exists, has quota, and rejects the request envelope
itself. It is not retryable on the same route — swap the route or drop the option — and because the message
quotes the *provider*, it reads like a payload bug in your task when the task is fine. Four routes failing
in one wave on four different causes (context floor, disabled model, 400 body, dry pool) is an inventory
problem, not a fleet problem: validate each route before composing the batch rather than triaging them
one at a time after the call.

### A route below the context floor rejects the WHOLE batch

`delegate_task` validates routes before starting any child, so one invalid model aborts the entire call —
**0 of N tasks run**, and the error names the *model*, not the task, which reads like one child failing.
Measured: a single option resolving to a model serving a 26,214-token window against the 64,000-token
minimum turned a four-task wave into zero tasks.

- Check the served context window for every distinct route before a wide dispatch — existence is not
  enough, the window is a hard gate.
- A batch failure with zero children started is a *validation* failure, not a fleet failure. Fix the route
  and re-issue the identical tasks; there is nothing to salvage from the first attempt.
- Keep the rejected batch's task definitions so the re-issue is a one-field edit per task.

### An exhausted pool is not a slow route

"N keys are paused by provider free limits" is a whole-pool statement: every fallback slot pointing at the
same warm provider fails together, and a retry a minute later fails the same way. The symptoms look like
flaky children — one lands, one dies at 167 s, a retry dies at 82 s — while the pool is the single cause.

- Separate the two by message: `paused by provider free limits` = pool is dry; a limit on one call = that
  route is throttled. Only the second is worth re-routing around.
- When the pool is dry, stop spending wall clock on dispatch. Compute the deterministic deliverable
  in-parent and write it under a different filename so a late child cannot clobber it.
- **A wave is not progress until a child returns.** Dispatched-and-waiting and dispatched-and-doomed look
  identical from the outside, so never report a wave as "running" in place of a result you owe.
- **A child marked FAILED may already have written its artifact — check the path before re-dispatching.**
  A task that ran 99 api calls over ~68 minutes, wrote a 42.6 KB artifact with 46 findings, and then died
  on a 429 while summarising is reported as failed, and its consolidated status says nothing about the
  file on disk. Triage a failed wave in this order: (1) does the declared output path exist, and is its
  mtime after the dispatch; (2) does it parse and carry the fields the schema asked for; (3) only then read
  the failure class and decide to re-dispatch. Re-issuing a task whose artifact already landed duplicates
  work, races the same filename, and throws away a complete result because the transport gave up after it.
  State the split when reporting — `dispatched N | artifacts landed M | failed-with-artifact K` — so a
  delivery failure is never counted as a missing analysis.

### Editing the option table without breaking the config

An option's `description` string that contains a colon-space (`repointed: because ...`) is a YAML mapping
that terminates the scalar, and the whole `config.yaml` stops parsing. Quote it or drop the colon. After
any edit: `yaml.safe_load` the file, run `hermes config check`, and keep a timestamped backup — this is
always-on context, so a broken config is felt by every cron job and agent on the box.

### A deeply nested `output_schema` fails the WHOLE call at parse time

`delegate_task` rejects the entire `tasks` array before any child starts when a task's
`output_schema` is deeply nested (nested `properties` inside `items` inside `properties`, with
nested `required` arrays). The error is a JSON parse failure (`Expecting property name enclosed
in double quotes`, or `Expecting ',' delimiter`) even though the JSON you wrote is valid — the
harness re-serializes the schema and trips its own parser. The call never dispatches, and
retrying the identical payload reproduces the identical error.

- Keep `output_schema` shallow: `{"type": "object"}` (or a single-level `properties` map). Put
  the exact required shape in the goal text instead — children write the JSON file to the given
  path and you read it back, so the schema is a guard, not the contract.
- A batch rejected at parse time is a validation failure, not a fleet failure: fix the schema,
  re-issue the identical tasks. Do not keep re-sending the same nesting.
- This is independent of content length — even one task fails when its schema nests.
- **Backslash Windows paths inside the `tasks` JSON fail parse the same way — use forward slashes.** A `C:\Users\...` literal in context/goal/schema strings trips the JSON parser (`Expecting property name enclosed in double quotes`), and the call never dispatches. Write all Windows paths as `C:/Users/...` in task payloads; this cost three retries before the ASCII-only forward-slash payload passed. Same rule as the YAML colon trap: the payload text must be plain JSON-safe ASCII.

## Tool-verified pools

Probing 40 candidate models with a forced tool call yielded a verified pool of 10, which then served
10/10 real tool calls (every child returned `get_price(ticker="AAPL")`) at 23 hops for 10 workers.
The hop count is the signal: a healthy pool serves one hop per worker, so 2.3 hops/worker means half
the pool is churning even while the wave reports success.

## Poisoned pool: non-chat models in the chat catalogue

Before blaming the router for a bad success rate, check WHICH models failed. On this host 906 of 1,285
failures in a 90-minute window were rerank/embed/video ids called as chat:

    rerank-2.5 324 · voyage/rerank-2.5 216 · rerank-v3.5 159 · voyage-rerank-2.5 54
    rerank-2.5-lite 54 · cohere/rerank-v3.5 54

They were `enabled=1` with `supports_tools=1` and a NULL `context_window`, so a pool query admitting
"tools=1 AND ctx IS NULL" pulled them in, and every hop on them was a guaranteed failure that looked
like a router defect. An agent reading those rows will conclude the router is broken and go tuning the
wrong knob — which is exactly what happened for a day.

Fix both ends:

1. Disable non-chat rows in the catalogue (`models` table): rerank, embed, whisper, tts, asr, flux,
   image, video, moderation, clip, stable-diffusion.
2. Filter by name in the pool query, because provider discovery keeps re-adding them.

After both, the same 10-wide cell dropped from 44.6 s to 7.9 s and the apparent failure rate fell ~70%
with no change to the router itself.

Even with the catalogue clean, rerank ids kept arriving: 652 of 706 "model gone" 404s in a 3 h window
were rerank requests while `enabled=1` rerank rows in the catalogue stood at zero. When the catalogue is
provably clean and the 404s persist, the caller is holding a stale id list — re-read the catalogue before
a sweep, and don't re-diagnose the catalogue twice.

### A low headline success rate is usually a caller problem

38.6% over three hours looked like a sick router. 706 of 1,523 failures were `404 model gone`, 277 were
`402 payment`, 72 `429`. Always classify failures before quoting a rate: a delivery rate on *valid,
funded* ids is the number that describes the fleet, and a raw percentage that includes dead-id probing
libels it.

## Child failure modes that are not the model's fault

Each of these looks like a provider outage and is not. Check them before re-dispatching.

### Oversized input kills the child with a rate-limit error

`HTTP 429: Rate limit reached: input token limit exceeded` is a *context* failure wearing a 429. It happens
when the child is pointed at a page or log big enough to fill its input budget — a 156 KB HTML page and a
612 KB one did it twice in one wave.

- **Never hand a child a file over ~100 KB to read.** Have the child write a script that regexes the file
  and prints only matches, or extract the numbers yourself and pass them in `context`.
- Say so in the goal. "Extract with a script, never load the file" survives; "extract headline numbers"
  does not — the child still tries `read_file` on the whole page first.
- If a child must audit a large artefact, give it a pre-built summary file and let it verify samples.
- **Recovery when a 429 hits at the tail (not at spawn): re-dispatch the SAME task on a cheaper route with an explicit char cap in the goal.** A 429 near the end of a large-read task leaves a rich partial output; re-dispatching on `option: fast` (e.g. qwen3.8-27b) with "read each file once, strip tags, first 3500-4000 chars per page" recovered 100% of such failures this session. The cause is input budget, not the fleet — the fix is a smaller read, not a different provider.

### A child's artifact can be confidently wrong

One audit returned 32 "mismatches" that were category errors — it compared a page's own 24-gate scorecard
against a different 14-check framework — and its `page_excerpt` field contained `<!DOCTYPE html>`, i.e. no
evidence at all. A sibling audit on the same wave produced 37 genuine, specific contradictions.

- Require the schema to carry a short **verbatim excerpt** of the matched text. An artifact whose evidence
  field is boilerplate is not evidence.
- Spot-check two or three entries against the source before quoting or publishing the artifact, and label
  the artifact `low confidence` when the check fails instead of passing it through.
- Deterministic parsing (regex over a file, counts, diffs) belongs in your own `execute_code`, not in a
  child. Reserve children for judgement, not for extraction you can script.
- **A status/flag a child derives from a data field is only as good as the field key it queried — check for alternate key names before trusting a child's "all X" claim.** One tracker stored stop prices under `stop`, `stop_px`, and `sl_px` by source; a child that read only `stop_px` reported "3 of 12 have stops" while another read only the literal status string and claimed "all 12 breached" — the truth (6 of 12 breached) required checking all three keys. When a child reports a derived count or verdict, re-derive it in-parent from the raw records (iterate the plausible key variants) before publishing.

### Never trust a commit message over the payload

A concurrent agent committed "adds 2xATR stops and 3xATR targets" and the JSON had `stop: null` and
`target: null` on every row. Read the file, not the log line, before reporting that work landed.

### Two agents editing one data file

When a second writer touches the same JSON mid-run you get `UU` on that path and the working copy stops
parsing. Recover with the stage views rather than picking a side:

    git show :2:docs/data/file.json    # your version
    git show :3:docs/data/file.json    # the incoming version

Merge field-by-field — keep their new rows and their fresher marks, layer your schema/summary on top —
then `git add` and continue. Overwriting either side throws away work that a commit message will still
claim exists.

## One-shot liveness is not evidence

Two traps that produced false "it works" readings:

- **Public catalogues.** SubQ, sambanova, modelscope and github-models all answer `/v1/models` with a
  200 and a full model list while the key is dead or absent. Call `/v1/chat/completions` (or the
  provider's real inference endpoint) before believing a credential.
- **Router-served fallbacks.** A 200 from the router does not name the model that answered it. Read the
  `model` field of the response; a route labelled `auto` will answer as some other model, and quoting
  "verified model X" from an `auto` call is wrong.
