# Benchmarking local LLM inference servers on one box

For "which local model/server is fastest" on a single machine: Ollama, LM Studio,
Kilo's bundled runtime, a hand-launched `llama-server`. Distinct from
`engine-head-to-head-benchmarking.md`, which is about judging a third party's
speed claim. This one is about measuring your own stack honestly.

## The equation that explains almost every result

Single-stream decode is **memory-bandwidth-bound**, not compute-bound. Every
generated token streams the weights once:

```
tokens/sec = bandwidth (GB/s) / bytes read per token
```

So a model can be "fast" only by making bytes-per-token small (fewer active
params, fewer bits per param). Dense models land at **60-80% of their bandwidth
ceiling** in practice; treat that as the realistic band, not 100%.

```python
ceiling = gpu_bandwidth_gbs / model_size_gb      # upper bound
realistic = 0.6 * ceiling                        # typical
```

If a measurement lands near the ceiling for the model's **FULL** size, the
runtime is reading everything — see the MoE pitfall below.

## Procedure

### 1. Establish what is actually running, and on which address

Three servers often coexist and are easily missed:

```bash
netstat -ano | grep -E ":11434|:1234|:4000" | grep LISTEN
```

Identify each listener's owner before believing a port is dead or alive:

```powershell
Get-CimInstance Win32_Process -Filter 'ProcessId=<pid>' | Select-Object -ExpandProperty CommandLine
```

**A server can bind only the LAN IP and not loopback.** Probing `127.0.0.1` then
reports "down" while the same service answers on `192.168.x.y`. Probe the host's
actual IP too before calling anything offline.

### 2. Unload everything, then verify VRAM is actually free

```bash
nvidia-smi --query-gpu=memory.used,memory.free --format=csv,noheader
```

Model listing gives no idea what is resident. A dormant `llama-server` can hold
several GB for a model you never called, and that headroom is the difference
between a model fitting and thrashing. Unload through each app's own interface
(`lms unload --all`, Ollama `keep_alive: 0`, kill stray `llama-server`) and
re-check the number.

Stop the baseline servers this way, not by guessing how to kill them:
- **systemd-managed services (e.g. Ollama) may refuse an unprivileged `systemctl
  stop`** ("Interactive authentication required"). Unloading the models through
  the API (`keep_alive: 0` per model) frees the resident weights — which is what
  matters for freeing the box — and the service can keep running.
- **vLLM often runs as a Docker container** — stop it with `docker stop <container>`;
  the process itself is root-owned and not killable by your user.
- The LiteLLM router and VS Code's Node helper both bind ports, so verify which
  process owns a port before assuming a model server is running there (see step 1).

### 3. Warm up before measuring anything

**The first request after a load is dominated by one-time cost.** Measured: 18
tok/s cold vs 1,838 tok/s warm for the same prefill on the same model — a ~100x
error. Send one throwaway call, then measure the second.

```python
run(model, prompt, n=8)          # warm-up: load + CUDA graphs + cache
measured = run(model, prompt, n=32)
```

### 4. Get timings from the server where it reports them

| Server | Where the numbers are |
|---|---|
| Ollama `/api/generate` | `eval_count`/`eval_duration` (decode), `prompt_eval_count`/`prompt_eval_duration` (prefill) |
| llama.cpp `/v1/chat/completions` | `timings.predicted_per_second`, `timings.prompt_per_second` |
| LM Studio `/v1/chat/completions` | **returns no timing block** — wrap the call in `time.time()` and use wall clock |

A wall-clock number includes HTTP and queueing overhead, so it is slightly
pessimistic against server-reported timings. Say which method each row used.

### 5. Match the thread count to the box, and sweep it

Report 1 / 2 / 4 / N threads, best-of-3. Scaling that turns over early (2T better
than 4T) is a host or config problem, not a model property.

### 6. Sweep the expert-offload split when the model is a MoE

This is the single largest lever on a card where the weights barely fit, and there
the default — everything on the GPU — is the **slowest** configuration. The
relationship is a **V, not a monotonic trend**: full offload is *fastest* when the
model fits comfortably, and only collapses once it barely fits. Always state the
overcommit condition alongside this curve, or it reads as "CPU offload is always
faster", which is false. One fresh server launch per value, everything else held
constant:
```bash
llama-server --model <moe.gguf> --host 127.0.0.1 --port <p> \
  -ngl 99 --n-cpu-moe N -fa on -c 4096 -np 1 --jinja
```

Measured curve, 20B MoE / 12.1 GB weights on a 12 GB card (decode tok/s @ VRAM used):

| `--n-cpu-moe` | 0 (all GPU) | 2 | 4 | 8 | 12 | 24 (all CPU) |
|---|---|---|---|---|---|---|
| tok/s | 28.8 | 82.9 | **90.5** | 63.7 | 49.6 | 27.2 |
| VRAM MiB | 11,785 | 11,670 | 10,973 | 9,352 | 7,722 | 2,877 |

The optimum sits at a SMALL non-zero value: a few expert layers off the card buys
headroom for the KV cache and roughly triples throughput. Sweeping only 0 and
"all" samples the two slow ends and misses the win entirely.

**The value is a layer index, so its range is the model's depth — not an arbitrary
number.** `--n-cpu-moe N` puts the experts of N layers on the CPU; N ≥ block count
is identical to `--cpu-moe`. Both MoE GGUFs in the local library have 24 layers, so
a proposed value of 30 was the all-CPU extreme wearing a tuning-point costume
(measured 121.4 → 35.8 tok/s on the model that fit). Read the block count first and
only sweep inside it.

**And the curve's shape depends on headroom, so the same sweep gives opposite
answers on two models.** Model that fits comfortably (gpt-oss-20b, 11.27 GiB on
12.2 GB, 24 layers): 0 → **121.4 ± 4.5**, 8 → 76.6 ± 1.1, 16 → 47.5, 24 → 35.8; the
default is already correct. Model that spills (NEO-20B Q5_1, 15.73 GiB): 0 → 10.4,
6 → 42.6, 12 → **47.9**, 16 → 35.7, 20 → 32.5; the default is the slow end. Run the
sweep, but predict from the fit: if the file fits with room to spare, 0 wins and the
flag only costs you.

**The first repetition is warm-up, and `-r 1` is therefore a different experiment.**
At `-r 1` on the same MoE, `--n-cpu-moe 8` read 67.8 tok/s against 60.8 at 0; at
`-r 5` the true numbers were 76.6 and 121.4 — the ordering inverted, not merely
blurred, because each config pays a different price for its first token. Never
publish a once-per-config table with an r=1 caveat attached; the numbers survive the
caveat's removal, and readers keep them.

Two caveats before you present the mechanism:

- **The “thrashing” explanation is inferred, not observed.** It comes from
  before/after free-VRAM numbers. Capture `nvidia-smi` *during* generation to show
  it, or label it a hypothesis; the curve itself is the reproducible part.
- **`--moe-cache-mib N` + `--moe-cache-cpu-share F` is the finer-grained
  successor** — a GPU cache holding the hot experts with the rest in CPU, instead
  of whole layers. Absent from many bundled builds, so check `--help` before
  planning around it. Reported constraint: the cache only fills on batches of ~32
  tokens or fewer, which matters for agentic use.
- **Measured: the expert cache LOSES at the offload optimum and wins only where
  there is headroom.** Same 20B MoE / 12 GB card, at `--n-cpu-moe 4` — the tunable
  optimum, already holding ~11 GB — a 2000–6000 MiB cache at any `--moe-cache-cpu-share`
  gave 8.7–69 tok/s against the ~92 tok/s baseline: about 1 GB of headroom is left,
  so the cache thrashes. On the all-CPU `-cmoe` path, where headroom exists, the same
  cache lifted **28 -> 59 tok/s (2.1x)** at 8.7 GB. The flag's value is therefore a
  function of **free VRAM at the chosen offload split**, not a property of the flag.
  Report the VRAM number beside every cache result or the comparison is unreadable.

- **The mid-range is where the cache actually pays, and it is the cell most often
  skipped.** Sweeping only the tuned optimum (no headroom) and the all-CPU extreme
  (nothing on the GPU) samples the two places the cache cannot help. At **higher
  offload with a cache sized to the freed VRAM** it is a genuine win: `--n-cpu-moe 10`
  + `--moe-cache-mib 3000` + `--moe-cache-cpu-share 0.95` gave **96.0 ± 2.9 tok/s**
  against a same-session baseline of **89.5 ± 0.6**. So do not generalise a
  `--n-cpu-moe 4` negative into "the cache is never a default" — that conclusion was
  true only for the split it was measured on.

- **Undersizing the cache is worse than not using one.** Same split, `--n-cpu-moe 10`:
  a 2000 MiB cache gave **53.5 tok/s** where 3000 MiB gave **~94**. The penalty is
  steeply non-linear because a cache too small for the working set thrashes on every
  miss. Size it to the VRAM the offload split actually released, and re-check when the
  split changes — the cliff is close to the useful value.

## The other half of the memory budget: the KV cache

Weights are only one axis. When you tune offload and stop there, you have optimised
half the budget. The KV cache is sized by context length × layers × heads × bits, so
its dtype is a first-class speed/memory lever:

- `--cache-type-k` / `--cache-type-v` accept lower-bit types (`q4_0`, `q5_1`, `q8_0`).
  Ollama's own runner launches with **`q4_0` for both**, so a hand-launched server on
  the default f16 cache is comparing a 4x-larger KV footprint against a tuned one.
- **But at short context, KV dtype is a no-op — measured, do not budget for a gain.**
  At `-c 4096` the cache is tiny, so f16 vs q8_0 vs q4_0 differed by only 30–55 MiB and
  96.2–97.0 tok/s, i.e. inside the noise of a same-session comparison. The "quantize
  the KV cache to free 1–2 GB" premise only materialises at **32k+ context**. Two
  consequences: do not spend a sweep on KV dtype when `-c` is small, and do not
  attribute a gain to it — an apparent +14% from KV quant was traced to thermal drift,
  with the f16 baseline itself moving 80 -> 89 tok/s as the box warmed.
- **A ~10% session drift can exceed the effect you are measuring.** When the baseline
  wanders 80 -> 89 tok/s while the candidate effect is ~7%, interleaving runs is
  mandatory and a same-session baseline is the only valid comparator. If the drift
  band is wider than the difference, the correct report is "indistinguishable" — not
  a win on whichever order happened to run second.
- Independent K and V widths, and a *precision tail* that keeps recent tokens in
  f16 while the body stays quantized, exist in performance forks (variance-normalized
  KV quantization at 2–8 bits, `--kv-tail-tokens`). If a measurement is KV-bound rather
  than weight-bound, this is where the next gain is — not in more offload.
- Before blaming the model for a low ceiling, check which cache dtype it ran with.
  Comparing two runs that differ in KV dtype is a flags comparison, not a model one.

## The streaming axis (distinct from CPU compute)

Expert offload has two strategies and they are **not** the same experiment:

| strategy | mechanism | characteristic |
|---|---|---|
| CPU compute (`--n-cpu-moe`, `-cmoe`) | experts stay in RAM, **CPU does the math** | bounded by DDR bandwidth + CPU cores |
| Expert streaming over PCIe/SSD | experts fetched to the GPU, **GPU does the math** | bounded by PCIe/NVMe; reported 2-3x over CPU compute on the same card |

If `--n-cpu-moe` plateaus well below the bandwidth ceiling, streaming is the untried
axis — not a bigger offload value. Conversely, do not attribute a streaming result to
CPU compute or vice versa; they will not reproduce.

## Pitfalls

- **Ollama, LM Studio and Kilo are all llama.cpp.** Before comparing apps, check
  for spawned `llama-server` children: Ollama ships and launches its own
  `llama-server.exe`. So an "app A is faster than app B" result is almost always
  a *flags* difference, not an engine difference — and claiming otherwise is
  wrong. The one real difference that survives this is a capability only one app
  exposes (e.g. LM Studio's speculative-decoding options).
- **Recover a well-tuned flag set from the running process.** When one server is
  visibly faster on the same weights, read the spawn command line and diff the
  flags. Good defaults observed in practice: quantized KV cache
  (`--cache-type-k q4_0 --cache-type-v q4_0`), explicit batching (`-b 512 -ub
  512`), `-np 1`. Launching by hand without these makes your own run the slow one
  and the comparison meaningless.
- **`-np N` is not free parallelism.** Parallel slots split one KV cache N ways,
  so per-request decode can collapse as N rises (measured 28.8 tok/s at `-np 1`
  vs a degrading 24 -> 14 -> 10 at `-np 4`). Default to `-np 1` for single-stream
  benchmarks.
- **`-fa` takes an argument.** Bare `-fa` swallows the following flag as its value
  (`error: unknown value for --flash-attn: '-c'`). Write `-fa on`. Keep it on: on a
  20B MoE at `--n-cpu-moe 16` it gave **47.5 vs 44.6 tok/s** decode (+6.5%), at the
  cost of slower prefill (128.1 vs 142.3 prompt tok/s) — decode is the axis that
  matters for chat, and `-fa on` is also a prerequisite for quantized KV.
- **Threads: 8 was the optimum on an 8P+16E hybrid CPU, and 16 was worse.** Encoder
  cores do not add decode throughput and can steal from the P-cores: `-t 4 / 8 / 16`
  → **39.1 / 46.1 / 43.2 tok/s**. Sweep `-t` around the P-core count, not the total.
- **Model size vs the card is a routing fact, not a fluke.** A model whose file
  exceeds usable VRAM will load "successfully" with almost no headroom and then
  degrade request over request. Check headroom after load; if it is tens of MB,
  expect the slowdown. A MoE does not exempt you — all experts must be resident
  even when few are active.
- **A MoE that barely fits behaves like a dense model of its FULL size — until you
  offload some experts.** Measured on a 20B MoE (3.6B active) whose 12.1 GB of
  weights sat on a 12 GB card: full GPU offload gave 28.8 tok/s, the ceiling for the
  full parameter count, with ~160 MiB free and throughput degrading request over
  request. The identical model at `--n-cpu-moe 4` gave **90.5 tok/s — 3.14x faster,
  using fewer MiB**. Sparsity was available the whole time; the card was too full to
  reach it. So never conclude "sparsity is not exploited" from a full-offload run —
  sweep the offload split first (step 6).
- **A model can be "smarter" and still the worse choice.** A 20B at 37 tok/s
  loses to a 7B at 117 tok/s for interactive agentic work, and leaves no VRAM for
  context growth or a draft model. Rank by decode rate first, then capability.
- **Capability metadata is only sometimes machine-readable.** Ollama exposes
  `capabilities` (`tools`, `vision`, `thinking`) via `/api/show` — use it to
  screen for tool support. A llama.cpp server reports only `completion` in
  `/v1/models` even when `--jinja` has tool calling working, so for llama.cpp
  verify tools by actually sending a tool schema and checking for a `tool_calls`
  response.
- **`lms load` is interactive.** Without `-y` it prompts a model picker and hangs;
  a partial key (substring) matches several models and also prompts. Pass the
  exact identifier from `lms ls` plus `-y`.
- **Reasoning models return empty `content`.** A populated `reasoning_content`
  with 0 chars of `content` is an answer, not a failure — read both fields, and
  give the budget 2-3k tokens.
- **Never conclude a feature "loses" from testing only the optimum and the extreme.**
  A flag sweep that samples the tuned best value (no headroom left for anything else)
  and the opposite extreme (all experts on CPU) describes a *line between two points*,
  not the feature. Freed VRAM is the currency these flags trade in, so the real search
  space is mid-range offload paired with a cache sized to what that split releases.
  Before declaring a negative, state which cells of the grid were never run.
- **A single reading is not a result.** One 100 tok/s outlier appeared once and never
  reproduced; the honest value was ~56. Run any candidate that looks like a winner at
  least 5 times and quote mean ± spread, and re-measure the baseline **in the same
  session** so both share thermal and clock state. A win that cannot survive repeats
  is the most expensive kind of false positive — it becomes the config you standardise on.
- **Peak tok/s is not the only objective.** A 92 tok/s config that occupies 11 of 12 GB
  cannot co-host a draft model, a second model, or context growth, while ~70 tok/s at
  5 GB can. When the box must share, **VRAM headroom is a legitimate win** — measure and
  report both axes instead of ranking on speed alone.
- **You usually do not need to build llama.cpp from source to get new flags.** Check the
  bundled `llama-server.exe` inside Ollama first: it is a recent upstream commit, is
  CUDA-built, and carries the newer MoE/expert-cache flags that Kilo's and LM Studio's
  builds omit. Verify with `--help` and `--list-devices` rather than assuming.
  The catch: its CUDA backend ships in a `cuda_v12/`/`cuda_v13/` subdirectory that does
  **not** auto-load for a standalone launch (`--list-devices` reports nothing). Flat-copy
  the DLLs from that subdirectory next to the exe — the loader searches the executable's
  own directory for `ggml-cuda.dll` — and the device appears. `GGML_BACKEND_PATH` takes a
  single DLL **file**, not a directory, so it will not fix this.
- **On Windows git-bash, `taskkill //PID n //F` fails** ("Invalid argument/option" —
  MSYS mangles the `//`-prefixed flags, and a file locked by a running download is
  not removable until the process dies). Use PowerShell instead:
  `powershell -NoProfile -Command "Stop-Process -Name curl -Force"` (or by Id).
- **Do not benchmark two GPU jobs at once.** A second `llama-bench`/model load running
  concurrently makes both sets of numbers meaningless — the shared card and clocks
  contaminate each side, and the corruption looks like a real result (throughput collapse,
  or worse, an inflated one). Serialise every GPU measurement; if a subagent is sweeping
  the card, stay off it until it reports.
