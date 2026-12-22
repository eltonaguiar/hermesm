# Modern options for sharing one GPU between agents

Research pass 2026-12-22, so the home-grown lease is a deliberate choice rather than a default.

## What our own setup actually does wrong

- `OLLAMA_NUM_PARALLEL` unset → parallelism is **per model**, not per server. On a card that
  cannot hold several copies it degenerates to 1, so two agents on the same model queue.
- `OLLAMA_MAX_LOADED_MODELS` unset → default 3×GPU count. Exceed it and Ollama unloads an idle
  model to make room; the next caller pays a reload.
- `OLLAMA_MAX_QUEUE` unset → FIFO of 512, then HTTP 503 "server overloaded". A slow caller looks
  like a failure, gets retried, and the queue gets worse.
- Seven Hermes provider entries point at the same two endpoints (`qwen3_4b`, `gemma3_4b`,
  `qwen4`, `ollama-launch`, `Ollama`, `ollama`, plus the aux vision entry). Different provider
  names, one process, one queue.

Source: Ollama FAQ and `server/sched.go`; summarised concretely in Rost Glukhov's
"How Ollama Handles Parallel Requests" (queue 512 default, 503 when full, `MAX_LOADED_MODELS`
default 3×GPU).

## Options, best fit first

1. **llama-swap** (github.com/mostlygeek/llama-swap) — the real successor to ad-hoc locks. One
   OpenAI-compatible endpoint that owns the child processes: on-demand start per requested
   model, `ttl` auto-unload, `unloadTimeout` for graceful stops, `cmd`/`cmdStop` for
   Docker/Podman, `hooks` to preload, `aliases`, per-request `stripParams`/`setParams`,
   `concurrencyLimit` per model, and two routing engines:
   - `group` (default): members share a group; `swap: true` means only one member runs at a time,
     `exclusive: true` means starting a member unloads every other group.
   - `matrix`: an expression DSL for arbitrary "which models may run together" rules.
   It also has `proxy:` per model, which fronts a server it does **not** own — that is the
   migration path for our two llama-servers, since it avoids restarting them and losing the LoRA
   and speculative-decoding flags. The `${PORT}` macro works in `model.proxy` as well as `cmd`.
   Trade-off: `ttl`/`unloadTimeout` only apply to models llama-swap started itself; a proxied
   server is never auto-unloaded by it.
2. **Tune Ollama instead** — `OLLAMA_MAX_LOADED_MODELS=1`, `OLLAMA_NUM_PARALLEL=2`, small
   `OLLAMA_MAX_QUEUE`, and treat 503 as "busy, back off". No new software; makes contention
   visible and bounded.
3. **LiteLLM as a single front door** (already on :4001) — per-deployment `rpm`/`tpm` limits,
   fallbacks, timeouts, Redis for shared counters across processes. Queues and rejects instead
   of colliding, and gives one place to see who calls what.
4. **vLLM** where throughput matters — continuous batching with `--max-num-seqs` bounds
   concurrency server-side, so the GPU multiplexes rather than swapping weights.
5. **Keep `flock`** for one-shot CLI callers — `flock -n -w 120 /tmp/model-$1.lock curl …` costs
   nothing and covers agents that never go through a proxy. Wrong to rely on it as the only
   guard; fine as the last line of defence.
6. **Cross-machine lease** — Redis `SET NX PX` or a retained MQTT topic with a TTL heartbeat. Our
   COMS broker already supports retained topics, so "in use by seat X until HH:MM" is
   implementable today. Design for the failure mode: a dead holder whose lease never expires.

## Recommendation

One llama-swap in front of the gx10 GPUs with `ttl` set and all seven provider entries pointed at
that single endpoint, with `flock` kept only for cron jobs that are not model calls. That turns
"agents jam each other" from a discipline every agent must remember into a property of the
deployment.

Draft config (untested) lives at `C:\Users\zerou\diag\llama-swap.gx10.yaml`. It uses `proxy:` so
nothing currently running is restarted.

## Caveats

- The Ollama figures are documented defaults, not measurements of this card's eviction
  behaviour. On GB10 (121 GiB unified, ~73 GiB free) eviction is unlikely to be the actual jam;
  the measured problem is per-model serialisation.
- llama-swap has not been deployed or benchmarked here yet.
