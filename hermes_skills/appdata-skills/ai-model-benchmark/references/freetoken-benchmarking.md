# FreeToken — edge-native MoE serving

FreeToken (FlashML, github.com/FlashML-org/FreeToken) serves frontier-scale MoE
models on consumer hardware by keeping expert weights in host RAM and streaming
the active set to the GPU (`offload`/`hybrid` strategies) or keeping them
resident (`fused`). It is OpenAI-compatible (`/v1/chat/completions`, `/v1/models`)
and Anthropic-compatible, defaults to port `1919`.

## Platform constraints (check before promising a bench)

- **Linux x86_64 only.** PyPI wheels and the `nightly` release assets are all
  `manylinux_2_27_x86_64` / `linux_x86_64`. There is no Windows or macOS build,
  and aarch64 (GB10/DGX Spark) is still roadmap — gx10 CANNOT install it from
  wheels, and a source build there needs a full CUDA 13 toolkit + nvcc.
- **Windows: the supported path is WSL2 with GPU passthrough.** Verify `wsl -l -q`
  has a distro and `wsl <distro> nvidia-smi` sees the card BEFORE promising a run.
- NVIDIA driver r580+ (CUDA 13) required; CUDA kernels JIT-compile on first use
  (needs nvcc when no prebuilt kernel-cache wheel covers the arch).

## Install (WSL2)

Install uv (astral.sh) first if absent — `uv` is the recommended manager — then:

```bash
uv venv --python 3.12 freetoken-venv
source freetoken-venv/bin/activate
uv pip install "freetoken[accel]"
ft --version
```

Copy the GGUF into WSL's ext4 first (`cp /mnt/e/... ~/models/`) — serving over
`/mnt` (9p) is slow.

## Launch

```bash
ft serve --model ~/models/<model>.gguf --host 0.0.0.0 --port 1919 \
  --moe-strategy offload --moe-cpu-layers auto --max-running-requests 1
```

Serve `--model` a single `.gguf` (split packs: pass the `*-00001-of-0000N.gguf`
first file, siblings beside it). Model id reported by `/v1/models` is the basename.
`--moe-strategy` default `auto` → `offload` on discrete GPUs; `fused` on
unified-memory GPUs (GB10). The verified-good recipe for gpt-oss on a 12 GB card
is the line above: `--moe-cpu-layers auto --max-running-requests 1` (see the pin
pitfall below — do NOT drop `--moe-cpu-layers auto`), launched with `setsid`/`nohup`
and output redirected to a file.

## Pitfall: WSL caps CUDA pinned memory — expert banks fail to pin

A MoE model's expert banks can need more **pinned** host RAM than WSL allows
(measured: gpt-oss-20b MXFP4 needed 9.5 GiB, pin budget 7.8 GiB). The engine
fails with:

```
ValueError: expert banks need 9.5 GiB of pinned host RAM but the pin budget is 7.8 GiB
(WSL caps CUDA pinning; FREETOKEN_PIN_BUDGET_GB overrides); pass --moe-cpu-layers auto
```

**The pin budget is a hard WSL cap (~7.8 GiB) and does NOT grow when you raise
`.wslconfig memory=`** — bumping RAM to 48 GB left the budget unchanged and the
launch still failed until `--moe-cpu-layers auto` was added. The working fix is
to launch with `--moe-cpu-layers auto` (it locks layers over the pin budget and
lets the engine fall back for them) once the full CUDA toolkit is installed.
`--moe-cpu-layers auto` fails with `KernelSelectionError` (gpt-oss per-expert
biases have no CPU executor) **only when the CUDA toolkit is missing/incomplete** —
that error is a JIT-build symptom, not intrinsic to the flag; after the toolkit
install the same flag launches cleanly and serves normally. Do not conclude the
engine is broken — errors are in the startup log, not the API; the API returns
503 Service Unavailable until the engine finishes loading.

## Supported GGUF architectures (map to what you already hold)

`qwen35moe`/`qwen35` (Qwen3.5/3.6 MoE+dense), `qwen4exp` (Qwen3.8-Flash-Next
— same Arch as the Strata packs), `qwen3moe`/`qwen3`, `qwen2`, `llama`,
`gemma4`, `glm4moe`, `glm5-next`, `deepseek4`, `minimax-m2`/`-m3`,
`muse-glimmer`, `gpt-oss` (gpt-oss-20b/120b), `flint`, `ricursive`.

## Pitfall: JIT kernel build needs a full CUDA toolkit, not pip nvcc

First-run GGUF kernels JIT-build with nvcc from `CUDA_HOME`. A pip-nvcc
(`nvidia-cuda-nvcc`) include tree is incomplete — the build dies with
`cuda_fp16.h: fatal error: nv/target: No such file or directory`, and torch ships
no nvcc at all. Install the full cuda-toolkit via the NVIDIA apt repo and set
`CUDA_HOME` before launch (also symlink `lib64` if the layout has `lib` only):

```bash
curl -sL https://developer.download.nvidia.com/compute/cuda/repos/ubuntu2404/x86_64/cuda-keyring_1.1-1_all.deb -o /tmp/cuda-keyring.deb
dpkg -i /tmp/cuda-keyring.deb; apt-get update
apt-get install -y cuda-toolkit-13-0
ln -sfn /usr/local/cuda-13.0 /usr/local/cuda
```

## Pitfall: killing and launching the server

- `pkill -f "ft serve"` from the same shell that then launches `ft serve` kills
  the shell itself (the pattern matches the script's own command line) — use
  `pkill -f "^.*/ft serve"`, kill by port, or skip the kill when you know the
  old server is gone.
- Pipe `ft serve` output through `head`/`grep` in the same command and the pipe
  closes once the head window fills, delivering SIGPIPE and killing the server
  mid-load — redirect to a file (`> ~/ft-server.log 2>&1`) instead, and re-check
  the log with a separate call.
- `--moe-strategy offload` on a 12 GB card leaves ~0 VRAM headroom; the first
  real completion after model load pays a long CUDA-graph capture and the JIT
  build, so probe with an actual `chat/completions` call (not just `/v1/models`)
  and give it minutes before judging failure.

## Measure sustained decode, not just cache-friendly TPS

A repetitive benchmark prompt (small, stable active-expert set) can show ~114 TPS
while a general workload thrashes the MoE slot cache and collapses to ~17–24 TPS
(measured: 613 GPU slots vs 768 expert instances for gpt-oss-20b; `--embed-weights host`
grew the cache 613→660, modest). Report the cache-friendly TPS as the upper
bound, and run a sustained 200-token general-decode probe to get the number that
represents real agent work.

## Bench it like any other local engine

Use `scripts/bench_client.py` (copy into the mermaid_bench workspace) against
`http://127.0.0.1:1919` once `POST /v1/chat/completions` returns `choices` (not
503). The server takes a while to load a multi-GB GGUF on first launch — probe
with a real chat call, not just `/v1/models`, before starting the bench.

**Reasoning models (gpt-oss, Qwen3, DeepSeek) return their output in
`reasoning_content`/`reasoning`, not `content` — any benchmark harness that reads
only `content` sees empty responses and fails every task.** Make the extraction
fall back: `msg.get("content") or msg.get("reasoning_content") or msg.get("reasoning")`.
For Qwen3 on Ollama, `"think": false` in the request disables thinking so
`content` is used directly; for API models that accept it, `reasoning_effort:
minimal` shortens reasoning. Both are needed to get comparable, checkable
outputs, and this applies to every local benchmark harness, not just FreeToken.

For MoE-offload tuning, FreeToken's own `ft bench bw --model <checkpoint>`
calibrates the PCIe-vs-CPU split for `hybrid`; run it once per machine+model if
you chase decode speed.
