---
name: hermes-model-fallback-repair
description: Repair Hermes model fallback chains with live probes.
version: 1.0.0
author: Hermes Agent
license: MIT
metadata:
  hermes:
    tags: [hermes, fallback, models, providers, router]
    related_skills: [hermes-agent, hermes-models-admin]
---

# Hermes model fallback chain repair

## When to Use
When the primary model/provider keeps failing or "models keep falling back" — degraded replies, visible fallback warnings on every request, or a cascade through many dead entries. Also use when a provider key stops working and you must decide which routes to keep in the chain.

## Procedure

1. **Start with the DEFAULT model, not the fallback list.** A broken `model.default` (e.g. a provider returning 401) makes every turn burn the entire chain before one succeeds. Read `hermes config get model.default` and `model.provider`, probe that default live, and if it is dead set a healthy default first (`hermes config set model.default <model>` + `hermes config set model.provider <provider>`) before touching `fallback_providers`. A fallback list is only reached after the default dies, so fixing the list alone leaves the visible cascade.
1b. **Inspect the current chain and auth.** `hermes fallback list` shows the primary + ordered fallback entries; `hermes auth list` shows which credentials are configured and their state (a `rate-limited` mark is a live signal).
2. **Live-probe EVERY candidate route with a real `/chat/completions` request using that provider's EXACT env-key name.** A probe that omits the key (or uses the wrong env var) returns 401 falsely — map each provider to its key name (e.g. mercury→`INCEPTION_AI_KEY`, subq→`SUBQ_API_KEY`, freellmapi→`FREEELLMAPI_UNIFIED_KEY`, deepseek→`DEEPSEEK_API_KEY`). Treat HTTP 401/410/Gone and timeouts as dead; a 200 with any content as healthy.
3. **Rebuild the chain from verified-healthy routes**, in the user's standing priority order, dropping dead routes. Back up `config.yaml` first, then `hermes config set fallback_providers '<json>'`. Keep the chain short — 3–5 healthy entries beat 10 that include dead ones.
4. **Verify end-to-end** with `hermes chat -m <each-healthy-model> -q "Reply with exactly: OK"` returning a clean answer; confirm the primary path and at least one fallback path.
5. **Report which routes are dead** (with the HTTP code) so the user can decide whether to refresh those keys rather than silently dropping them forever.

## Compression model: slow or dead thread summaries

Compaction is a SEPARATE model call made by the compression model, not by the main model -
so "summarizing takes 3+ minutes" is a route problem, not a context-window limit.
Configuration lives under `auxiliary.compression` in
`C:\Users\<user>\AppData\Local\hermes\config.yaml` (`provider, model, base_url, key_env,
context_length, timeout`); the global `compression:` block only tunes WHEN it fires (`enabled`,
`max_attempts`, `idle_compact_after_seconds`, `target_ratio` — 0.2 rewrites the thread down to 20%
of its size, the expensive part). A 3+ minute "summarizing thread" pause is the auxiliary model's
API latency, NOT the main model's context window — check this block before blaming the main model.

Probe each candidate exactly like a fallback route - a real `/chat/completions` call, then
one with a realistic long input (~15k tokens) and a generous timeout:

- HTTP 402 Insufficient Balance -> that key is out of credits.
- HTTP 400 `Model '<id>' does not support completions requests` -> a decisions-only model;
  it can never compress, no matter how large its window.
- no first token within 90 s -> too slow for compression even if it eventually answers; a
  model that is fine for chatting can be unusable in this role.

Then point compression at a verified fast route, keep a timestamped backup of
`config.yaml`, and re-test with the long input. Set each value through the CLI — the file tools
refuse to write `config.yaml` ("Refusing to write to Hermes config file"), so a `patch`/`write_file`
edit is not an option:

```bash
hermes config set auxiliary.compression.provider custom:freellmapi
hermes config set auxiliary.compression.model auto:reliable
hermes config set auxiliary.compression.base_url http://127.0.0.1:31415/v1
hermes config set auxiliary.compression.key_env FREEELLMAPI_UNIFIED_KEY
hermes config set auxiliary.compression.timeout 300
```

Then read the block back to confirm. Resolve the key from `...\hermes\.env` in-process and never
print it. Probe local Windows routers from PowerShell `curl.exe`: on this host bash's `curl` is a
Linux build, so `127.0.0.1:<port>` from bash is not Windows' loopback (see
`windows-native-path-mangling`). Measured verdicts on the fleet router: `deepseek-chat` HTTP 402
Insufficient Balance; SubQ `snap` HTTP 400 "does not support completions requests"; `subq-savant` no
first token within 90 s; freellmapi `auto:reliable` HTTP 200. A router-wide
`429 ... keys are paused by provider free limits` is transient load — re-probe after the stated reset
instead of replacing the model. Also confirm each model's declared
`context_length` matches the provider's documented window: an under-declared value makes
compaction fire far too early and reads as a model limit (`GET /models` usually omits the
field - the provider's docs page is the source of truth). Measured SubQ windows (docs.subq.ai):
`subq-savant-1.4` / `subq-savant-latest` = 4,194,304 tokens (4M, shared across input+output),
`subq-snap-latest` = 393,216 tokens (384K). `subq-snap-latest` is a decisions-only model: it
answers HTTP 400 `Model 'subq-snap-latest' does not support completions requests` on /chat/completions,
so it can never be the compression model.

## Pitfalls

- **A chain dominated by one backend is a single point of failure.** If many entries share one router (e.g. five freellmapi routes), that router exhausting once burns all of them. Dedupe to the healthy ones.
- **A pinned model id disables the router's own failover.** When a free router answers `429` with `cause: chain_exhausted` and the hint `This request pinned model '<id>'; use "auto" to allow other models.`, the pin IS the cause: the router may only retry the one model whose keys are paused, so every pinned hop dies in sequence. Keep at most ONE pinned hop per router (as the last-resort entry), make the first router hop an unpinned alias (`auto` / `auto:reliable`), and point the provider's own default at the unpinned alias (`providers.<router>.model: auto:reliable`) so a model-less call never pins. Put non-router routes between router hops so a saturated pool cannot consume the whole chain.
- **Editing `config.yaml`'s chain alone gets reverted.** A reconciling cron owns its own hardcoded desired list; update that script in the same change and assert live == desired (same order, distinct provider+model pairs). Otherwise the next run either restores dead entries or reports a permanent mismatch nobody reads.
- **`fallback check --live` exiting 1 is not a health verdict — read the Status column.** A router alias that answers with a different id (upstream rename, aggregator echo) reports `model_mismatch` and turns the exit code red on a chain where every hop answered 200 in under 3 s. Judge by the count of `ready` rows and their latencies; do not repin a model to silence a cosmetic mismatch.
- **Prune a provider's `models:` cache against the live list, not just the id that 400'd.** After fixing whatever hands out a dead id, delete the stale ids from that provider block — `GET <base_url>/models` with the gateway's admin/master key is the source of truth — or a picker keeps offering them. A session already pinned to the dead id keeps 400ing until its model is re-picked; the config cannot unpin a live tab.
- **Wrong env var → false 401.** The provider's key variable may differ from the provider name; read the actual `.env` key names before probing, or good routes look dead.
- **Do not trust the configured chain or a prior snapshot — probe live.** Keys rotate and quotas reset; a route that worked yesterday may be dead now.
- **Dead routes at the head cost a failed attempt + a visible warning on every request.** Sink or remove them rather than leaving them.
- **A 400 `Invalid model name` is a dead model ID, not a dead provider.** It is non-retryable, so every turn dies on
  the first attempt and the whole fleet reads as "models are failing". Before blaming a route, call
  `GET <base_url>/v1/models` and confirm the exact id is listed: a provider's `models:` block in `config.yaml` is a
  discovery *cache* that can advertise ids the endpoint rejects, and a skill's route table can keep recommending a
  renamed id long after it 404s. Listing the id is necessary but not sufficient — finish with a real
  `/chat/completions` call, because a listed id can still fail on completion. Conversely, an all-green `/models`
  sweep proves nothing: every configured endpoint can answer `/models` 200 while completions die on one bad id, so
  never report "all providers healthy" from a listings sweep alone. Fix whatever hands out the id (grep the skill library, not just the config) — a real
  provider outage does not produce a 400 that names one model.
- **A model name belongs to the endpoint, not the vendor.** The same vendor serves the id on one base_url and rejects it
  on a gateway that passes through another family, so a session pinned to the wrong base_url 400s while the provider is
  healthy. Test the model against the base_url the failing session actually used.
- **Probe the route again before editing anything.** A burst of `429 … keys are paused by provider free limits` or
  `502 out_of_credits` from one free router is that router cycling its key pool; a re-probe a minute later usually
  answers 200. Report it as load and concurrency, not as a broken route to remove.
- **Edit `config.yaml` line-wise, with a backup and a parse check in the same call.** Rewriting a provider block from
  a regex with the wrong indent produces `mapping values are not allowed here` at the first key after it; take a
  timestamped copy, replace the block by slicing on its exact indentation (provider 2 spaces, keys 4, list items 6),
  then `yaml.safe_load` the result and restore the backup immediately if it raises.
- **`hermes config set` on a list index needs per-key calls — not a combined value, not `append`.** `hermes config set fallback_providers.append 'provider=... model=...'` fails (`invalid literal for int() with base 10: 'append'`); a combined `fallback_providers[0] 'provider=... model=...'` also drops the value **and can silently truncate the whole list** (a 6-hop chain came back as 3 hops after one combined write, with only a "not a recognized config key … saved anyway" warning). After any index write, re-read `hermes config get fallback_providers` and restore trimmed hops one key at a time. Set one key at a time: `hermes config set fallback_providers[1].provider custom:freellmapi` then `... fallback_providers[1].model auto:reliable`, and verify with `hermes config get fallback_providers` after. `hermes config edit` opens an interactive editor and hangs in automation — avoid it. **Do not plan to edit `config.yaml` with file tools either:** the config guard refuses agent writes ("Agent cannot modify security-sensitive configuration with file tools"), so every change goes through the `hermes` CLI and the backup is for reference, not for copy-back restores.
- **A dead default model is the cascade, not the fallback list.** If `model.default` points at a provider returning 401/402, every request walks the whole chain first. Probe the default and repoint it to a healthy model before tweaking fallback entries; this was the actual root cause when every turn showed a multi-hop fallback.
- **A slow first token is latency, not death.** A reasoning model can take >20 s to answer at small `max_tokens` and
  blow a short probe timeout while a 90 s probe returns 200. Re-probe with a generous timeout and a realistic
  `max_tokens` before declaring a route dead; only a hard 404/400/401 or a repeated timeout at 90 s is dead.
- **A flagged `rate-limited` credential may only be paused**, not dead — if the user wants it kept, probe again later rather than deleting the key permanently.
