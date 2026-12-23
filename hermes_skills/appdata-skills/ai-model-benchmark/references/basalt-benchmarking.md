# Benchmarking Basalt (Blackwell local engine)

Basalt (`jesdga95/basalt`) is a Strata fork for NVIDIA Blackwell (sm_120/sm_121).
Packs are self-contained `.basalt` files (not GGUF, not Ollama blobs). Official
speed numbers come from `basalt-bench`, not from a 220-token OpenAI-compat smoke.

## Do not stall on pack choice

When the user asks to bench Basalt, pick a pack from Hugging Face file sizes vs
this card's VRAM and start the download. Do not ask which pack, and do not treat
"no `.basalt` on disk" as a terminal blocker.

On a **12 GB Blackwell** card, prefer a MoE that can spill unused experts to RAM:

| Priority | File | Approx size | HF repo |
|---|---|---|---|
| First | `Inkling-2-Mini-NVFP4-MX8.basalt` | 19.6 GB | `jesdga/Inkling-2-Mini-Basalt` |
| Alt ~20 GB | `Qwen3.8-27B-QUASAR-NVFP4.basalt` | ~20 GB | `jesdga/Qwen3.8-27B-Basalt` |
| If RAM spill is OK | `Qwen4-35B-A3B-NVFP4.basalt` | 34.4 GB | `jesdga/Qwen4-35B-A3B-Basalt` |
| Avoid first | Gemma 4 12B/26B dense FP8 | 14–18+ GB | `jesdga/Gemma-4-Basalt` |

Dense FP8 near card size OOMs more often than a larger MoE with RAM experts.
Vendor decode tables assume a bigger card with all experts resident; a 12 GB
run will be slower — quote *this* box, not the README table.

Confirm byte size with `HEAD` on the HF resolve URL (`content-length`) before
pulling. Check free disk first. Download:

```bash
hf download jesdga/Inkling-2-Mini-Basalt Inkling-2-Mini-NVFP4-MX8.basalt --local-dir <models-dir>
```

An `.incomplete` file whose size already equals `content-length` is a finished
blob waiting for `hf` to rename it — wait for exit 0, do not re-download.

## CUDA 13 runtime (Windows zip has none)

Release zips do not ship CUDA. Without cudart/cuBLAS 13, `basalt.exe` can exit
immediately with no message (Windows `0xC0000135`). A full CUDA toolkit is not
required if another product already ships the v13 DLLs. On this Windows host,
Ollama's `.../Ollama/lib/ollama/cuda_v13` has `cudart64_13.dll`, `cublas64_13.dll`,
`cublasLt64_13.dll`. Prepend that directory to `PATH` for the bench process, then
confirm `basalt.exe --help` prints usage (not empty / exit 127).

`basalt-bench --hardware` needs no pack (CPU/RAM probe). GPU decode needs a pack.

## Official bench command

```bash
export PATH="<cuda_v13>:$PATH"
cd <extracted>/basalt-v*-windows-x64
bin/basalt-bench.exe --model <pack>.basalt -r 5
```

Require `-r 5` and quote the spread (same rule as llama-bench). Report the four
rows the tool prints: conv, struct, prose, pp16384 (engine + wall). Do not mix
those decode numbers into the fleet's 220-token e2e Speed table without a
separate section and method line.

Engine log path is printed as `basalt-bench: starting ... (log: ...)`. After the
run, stop leftover `basalt.exe` so weights do not stay resident.

## This box's working install (verified 2026-12-21, do not re-download)

- extracted dist: `C:/Users/zerou/repos/basalt-v0.7.3/basalt-v0.7.3-windows-x64` —
  `bin/basalt.exe` (v0.7.3, build fc721dec25), `bin/basalt-bench.exe`, `basalt-probe.exe`,
  `basalt-vision.exe`; the Python venv and `basalt_config.json` are already at the archive root
- packs: `C:/Users/zerou/repos/basalt-models/` — `Inkling-2-Mini-NVFP4-MX8.basalt`,
  19,606,374,189 B
- confirm the engine before benching: CUDA 13 on PATH, then `basalt.exe --version` → `v0.7.3`

`-r 5` reproduces across sessions here (2026-12-13 vs 2026-12-21): pp16384 4874±121 ·
conv 87±11 (accept 73.6, draft 1.41) · struct 154±21 (accept 95.1, draft 6.18) · prose 74±8.
The cold first repetition beats the mean by 20-25% on every decode row, so never present run 1
as the result.

## Sanity-checking someone else's throughput claim

Engine-agnostic method (artifact verification, KV-per-token and decode-ceiling formulas, flag
consistency checks, peak-vs-sustained reporting): `references/benchmark-claim-verification.md`.
The numbers below are the Basalt/Qwen4 worked example — read both when judging a `.basalt` claim.

`ukisai/Swift-Qwen4-35B-A3B-Basalt` → `Swift-Qwen4-35B-A3B-NVFP4.basalt`, 34,384,266,875 B
(32.0 GiB), plus an MXFP8 variant. Base config `Qwen/Qwen4-35B-A3B`: 40 layers, **2 KV heads**,
head_dim 256, 256 experts / 8 routed, max_position 1,048,576 — i.e. only **40.0 KB/token KV at
INT8**, so 512K context costs 20.0 GB and the full setup is 52 GiB, which fits 16 GB VRAM + 64 GB
RAM with experts offloaded (453K observed is about where it runs out).

Derive the speed bound from routing, not the vendor label: 8-of-256 routing is ~0.63 GB/token,
so a 5070 Ti (896 GB/s) has a **1,429 tok/s** naive ceiling and ~716 tok/s peak structured is 68%
of bound — credible. Using the "A3B" figure or the 12 GB 5070's 672 GB/s instead yields a false
"physically impossible" verdict. Always pin the exact card (5070 ≠ 5070 Ti) before judging, and
read the active-param count off the routing table (`num_experts_per_tok` / `num_experts`), never
off the model name.

**Do not declare a claim impossible on one arithmetic pass.** Two independent inputs decide it —
the card's bandwidth and the routed active-param count — and guessing either flips the verdict in
both directions (a 1.8x "over peak" call was wrong on both). When the verdict would be accusatory,
re-derive it from `config.json` and the exact GPU SKU, then state the correction if the first answer
was wrong.

**Check the launch flags against the stated hardware — inconsistency is a finding, not fraud.**
`--gpu 1` on a single-GPU box (only index 0 is valid), `--max-running 2` alongside a claim about
four concurrent requests, or a 512K context on a card+RAM budget that cannot hold the KV — each
means the numbers and the config description do not describe the same run. Report it as "config
does not line up" and name which value the reproduction would need; do not call the operator a liar
and do not silently smooth it over.

**Quote peak and sustained as different numbers, always.** A "716 tok/s peak" and a `-r 5` mean of
154 are both true and not comparable; peak is the cold/best repetition and runs 20-25% above the
mean on every decode row here. Any third-party table you pass on must be attributed as peak or
sustained, or the reader ranks two different measurements as one.

## Smartness still required

`basalt-bench` is speed only. Serve the pack and run the mermaid battery through
the OpenAI-compat port before claiming a winner vs Ollama/Strata. `validate.mjs`
must receive a **file path or stdin `-`** — passing the diagram text as argv is
treated as a filename. The JSON field is **`parseOk`**, not `ok`; require
`parseOk` and ≥2 nodes and ≥1 edge.

`.basalt` packs do not load in Ollama, LM Studio, llama.cpp, or Kilo. Those
clients can only *call* Basalt as a remote OpenAI endpoint. Health before use:
`GET /health` with `service=basalt`, `loaded=true`, `loading=false`; then
`GET /v1/models` for the alias (config `alias`, often `inkling`). No API key on
the default local serve. If health is down or `loaded` is false, skip the
endpoint — do not send work.

A running `basalt serve` owns the GPU. Stop it before `basalt-bench` (and the
reverse): both start `basalt.exe` and co-residency invalidates tok/s. Kill the
serve process by its session id, run the bench, then restart serve — the pack
loads in ~8–13 s and `/health` reports `loaded:false, loading:true, percent:N`
until it is ready, so poll `/health` for `loaded:true` before declaring the
endpoint back up.

Write `BENCH_BASALT_<PACK>.MD` plus `results/` JSON and regenerate HTML. Name
result files so the generator can badge the engine (`basalt` in the filename).
Keep the engine table (pp/tg rows) **and** append an ELI5: one token ≈ 0.75
English words, chat tok/s as words/s, mermaid X/6 as “can it repair diagrams”.
Do not drop the technical rows to make it friendly.

## Serve (Windows, one card)

Python venv at the unzipped archive root (`pip install -r requirements.txt`).
Config v2 example: one model path, `alias`, `gpu: 0`, `kv: int8`, `max-context`,
`server.port` (8080). `bin/basalt.exe serve --config basalt_config.json` with
CUDA 13 on PATH. `/health` stays `loaded:false` until weights land (~13 s for
Inkling). Chat: `POST /v1/chat/completions` with `model` = alias,
`reasoning_effort: none` for direct answers.

Speculative decode (DSpark) is inside the Inkling pack: the drafter guesses a
block, the big model verifies. High accept (struct) raises tok/s; prose accept
is lower. `--spec 1` is the no-draft baseline. The engine reports `accept %` and
`draft len` per row — read those before changing flags, because the draft window
is the lever and its payoff is workload-dependent.

### Measured A/B on a 12 GB spill (Inkling-2-Mini, same box)

Baseline `kv int8`, default spec window, `-r 5`:
pp16384 4826±247 · conv 80±3 (acc 72%, draft 1.21) · struct 154±17 (acc 91%, draft 6.04) · prose 74±8 (acc 53%, draft 1.12)

`--kv nvfp4 --spec 5`, `-r 3`:
pp16384 4659±21 · conv 92±10 (acc 71%, draft 1.41) · struct **143±24** (acc 96.7%, draft 3.54) · prose 84±6 (acc 53%, draft 1.12)

Result: the narrower window *lost* on structured decode (154 → 143) even with a
higher accept rate, because fewer drafted tokens per verify pass outweighs the
acceptance gain, while chat/prose gained and prefill lost. **Verdict: keep the
default spec window and `kv int8` for a coding/JSON workload; do not adopt
`--kv nvfp4 --spec 5` as a blanket default.** General rule: a shorter `--spec N`
is a *trade* (better on chatty output, worse on long structured generations), not
a free win — treat any single-line "recommended launch config" from a web AI as a
hypothesis to A/B, and require the workload you actually care about to improve.

Do not pull the 34 GB Qwen4 pack until the A/B is done.

## Dominance vs the Windows Ollama baseline

Pin `win_ollama_gemma3_4b` (220-token e2e + mermaid 6/6 on the fleet page) as the
Windows local baseline — do not substitute `qwen3:4b` (raw-speed pump, often 0/6
or 3/6). Inkling on Basalt does not dominate Gemma 3 4B on this 12 GB card unless
both axes beat it. Official `tg conv` is not the same protocol as 220-token e2e;
report both, never rank them in one column.
