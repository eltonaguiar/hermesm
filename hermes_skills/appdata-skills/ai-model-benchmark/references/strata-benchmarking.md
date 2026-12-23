# Benchmarking Strata (local inference engine)

Strata is a component-based local inference engine (separate control + engine
packages, model packs in `.strata`/GGUF form, OpenAI-compatible `/v1` API).
It is a first-class local benchmark target like Ollama/vLLM.

## Pick the model and engine for the card

- **Qwen4-35B-A3B is a native Strata family since 0.2.26** (refined in
  0.2.27/0.2.28). It ships as official `.strata` packs + PLE lookup tables, not
  raw GGUF: install with the family-based `strata.py install` workflow (below),
  not by pointing `--model-path` at a GGUF. Supporting families (from `setup.py`
  FAMILIES): Qwen3.8-Flash-Next (Swift / Coder / Unsloth / Gyro / NVFP4
  variants), Qwen3.6-35B-A3B, Ornith-1.5-35B-A3B, Inkling-2-Mini, and
  **Qwen4-35B-A3B**.
- Packs: **Compact 11.49GB** (12–16GB cards), **Balanced 22.64GB**, **Ultra
  28.08GB** — each REQUIRES a PLE per-layer token-embedding lookup table (Q4
  11.52GB or Q8 21.76GB) which lives in RAM/disk, not VRAM. Optional sidecars:
  MTP draft (0.38GB, faster decode), Vision (0.89GB), Loop (0.15GB, ~15%
  higher quality at slower speed; off by default).
- **Prefer ISTA-DASLab GGUFs for Qwen3.8-Flash-Next** — Strata's own docs
  recommend ISTA-DASLab first, then Unsloth and other providers. The lab's
  repo is `ISTA-DASLab/Qwen3.8-Flash-Next-GSQ-RCO-GGUF` and its recommended
  quant ladder is **Q2_0, IQ2_XS, IQ3_XXS, IQ3_S** (plus Coder IQ1_M for
  coding). Filenames there follow `<model>-GSQ-RCO-<type>-0000X-of-00002.gguf`;
  check the repo's tree via the HF API to get the exact quant file names and
  shard counts before building resolve URLs. If you already hold a quant from
  another provider, the repo owner prefix in the name tells you the source —
  ISTA-DASLab names are unambiguously `<model>-GSQ-RCO-<type>`.
- Model by GPU: **Inkling-2-Mini SQ-10** (~10.47 GB) is the pack Strata builds
  for a **12 GB** card; Qwen packs need tens of GB of RAM experts and are for
  big-RAM boxes (e.g. DGX Spark GB10's 128 GB unified). A 12GB card + 64GB RAM
  fits the Compact qwen4-35B pack.
- Engine by GPU arch, from `strata-feed.json` (fetch from the latest release):
  - Windows + Blackwell sm_120 (RTX 5070 etc.): `cuda13` engine.
  - Linux aarch64 (GB10/DGX Spark, sm_121): `linux-aarch64-cuda-cuda13`.
  - Confirm `archs` in the engine manifest covers your GPU before benchmarking.

## Install native packs (family-based `strata.py install`)

Native qwen4-35B packs install via the control CLI and auto-fetch the required
engine component (no manual engine tarball step for this family):

```bash
cd "C:/Users/<u>/AppData/Local/Strata/components/control/<latest>"
./python/python.exe strata.py install --family qwen4-35b-a3b --model Compact \
  --ple q4 --data-dir D:/strata-data --no-start --yes
```

- `--check` (with `--yes`) dry-runs the PC-compliance gate first: GPU VRAM, RAM
  total, quant fit. A 12GB card + 64GB RAM passes Compact.
- `--ple q4` pulls the required PLE-Q4 table; omit tables at your peril.
- `--data-dir D:/...` keeps 20–70GB downloads off a crowded C:; verify free
  space on the target drive before (and during) the pull.
- On success it writes a start script (e.g. `run-qwen4-35b-a3b-compact.bat`)
  under `%LOCALAPPDATA%/Strata/install/` and prints the OpenAI-compatible
  `http://127.0.0.1:8080/v1` endpoint; model id is the pack slug (e.g.
  `qwen4-35b-a3b-compact`).
- Check `strata.py components engines` after update: the qwen4 family needs
  engine `strata-q4-lite` ≥0.1.74 (Control 0.2.26+). `strata.py update` alone
  may only bump Control; the engine component lands with the family install.
- **Reasoning budget pitfall:** default `effort=High` consumes the entire output
  token budget on `reasoning_content` and returns EMPTY `content` (measured 2/3
  runs with max_tokens=600). Send `reasoning_effort: off` in the request body for
  direct answers — pure-content decode is ~65 tok/s on the 12GB card (runs
  65.2/65.9/66.2), TTFT ~140–170ms, ctx 131072. This mirrors the reasoning-model
  pitfall in the skill body: harnesses that read only `content` see empty output
  until effort is disabled.
- **Quote the protocol-matched number, not the 600-token number.** On the fleet's
  standard 220-token protocol (temp 0, warm-up + 3 runs, prompt that fills the
  budget) the same Compact model benches 68.9 TPS (68.7–69.3) — the 65.x figures
  above are from 600-token runs. Fixed latency amortizes over longer outputs, so
  quote the TPS from the same max_tokens/prompt the comparison fleet used; never
  mix a 600-token run against 220-token rows.


## Install / place components

Control (the `strata` CLI) is a zip/tar.gz from the release. The engine is a
**separate** tarball that must sit in the per-user components dir — the control
never downloads it at start:

- Windows: `%LOCALAPPDATA%\Strata\components\engine\<version>-<platform>-<backend>\`
  (e.g. `0.1.72-windows-x86_64-cuda\`) containing the extracted engine files
  including `engine-component.json`.
- Linux: `~/.local/share/strata/components/engine/<version>-<platform>-<backend>/`.
- Verify with `strata doctor` or the engine scanner; it loads any subdirectory
  whose `engine-component.json` parses, so folder naming is flexible but version
  dirs are conventional.

## Launch headless for benchmarking

```bash
strata launch --model-path <model-file-or-folder> \
  --context 32k --parallel 1 --vision off --access local \
  --port <unused-port> --no-api-key --no-tui --yes --restart --output json
```

- Pick an unused port — 8080/8099 are frequently taken by other listeners; if
  `--port` is busy the launch exits with code 6 "already in use".
- For **multi-shard packs pass the FOLDER** containing all shards, not the first
  shard's path — pointing `--model-path` at `...-00001-of-00002.gguf` makes the
  launch hang or exit without ever binding the port (no `--port` listener, no
  procs entry), which reads as a startup hang when it is really a path error. If
  a launch shows no `/v1/models` after ~a minute, re-check the path form first.
- Wait for `GET /v1/models` (it lists the served model; verify the id matches the
  pack you meant).
- Strata reports `timings.prompt_per_second` / `predicted_per_second`, so record
  both server-reported decode and end-to-end wall-clock TPS.
- Squatting note: a 12 GB card runs SQ-10 at roughly 17-18 TPS decode — do not
  headline that against an 8B dense on the same card; compare same-box baselines.
- **For cross-host benching (Windows client → Linux gx10 server) launch with
  `--access lan`, not `--host`.** `--host 0.0.0.0` is NOT a strata launch option
  (CLI rejects it). With the default `--access local` the server binds 127.0.0.1
  and the Windows client gets connection refused (WinError 10061) on every call;
  `--access lan` binds the LAN address and the launch output then lists both
  `http://127.0.0.1:8101` and `http://<lan-ip>:8101`. Reach the LAN URL from
  the client. `--access lan` with `--no-api-key` leaves the port open to anyone
  who can reach it — fine for a bench, not for a persistent service.
- **Bench Strata models one at a time, never concurrently.** Launching a second
  Strata model while another is loaded shares VRAM and tanks the first's measured
  TPS (~10x here: Swift IQ2_XS read 5.8 TPS alongside SQ-10, then 56.1 TPS
  once SQ-10 was stopped). Strata's own launch notices this ("Two models at once
  may not fit in the graphics memory; the new one can fail to start"). Stop the
  previous model (`strata launch --stop --preset <name> --yes`) before benching
  the next, then relaunch and re-wait for `GET /v1/models` — stopping kills the
  engine process, so the old port stops serving and the next bench  would
  otherwise run against a dead endpoint.
- **Never swap the model on a port while a suite is mid-run.** If you launch a
  different model on the same port before the current model's mermaid/attempt
  suite finishes, the running client starts getting connection refused on the
  remaining cases and writes a bogus partial result (e.g. 1/6 solved with the
  rest `attempts: 0`). Finish one model's full suite, read its result file, then
  swap; a partial file must be re-run, not merged.

## Reuse GGUFs you already have (engine head-to-head)

Ollama model blobs ARE GGUFs, so you can benchmark the same weights under
Strata without re-downloading: read `~/.ollama/models/manifests/registry.ollama.ai/library/<model>/<tag>`
(as JSON; layer `mediaType` ending in `model` gives the digest), map digest →
`blobs/sha256-<digest>` file, confirm the `GGUF` magic bytes, then point
`strata launch --model-path <blob-file>` at it. This isolates engine
performance on identical weights versus a fresh-download comparison.

**Strata only runs models from its own catalog families.** The engine refuses
arbitrary GGUFs (including common sanit ones like DeepSeek, GPT-OSS, Gemma,
Llama, flint) with exit code 5: "these files cannot be used as they are ... this
model type is not supported by the Strata engine (add it as a Custom model API
with llama-server instead); ... this is not a model size Strata knows." The
supported families are what `setup.py`'s FAMILIES list: Qwen3.8-Flash-Next
(and its Swift / Coder / Unsloth / Gyro / NVFP4 variants), Qwen3.6-35B-A3B,
Ornith-1.5-35B-A3B, Inkling-2-Mini, and Qwen4-35B-A3B (since 0.2.26). Before
planning a download or launch cycle for an existing GGUF, verify its base model
appears in FAMILIES — do not attempt benchmark runs on unsupported
architectures, and remember qwen4-35B is installed as native packs, not by
pointing `--model-path` at a GGUF. Only quantizations of a supported family
(any quant listed in MODELS) will load; use `--custom-label` for your own
fine-tunes of those families.

**Exit code 5 is also the truncated-shard error — verify shards BEFORE launch.**
For multi-shard packs, Strata exits 5 with "the file is shorter than its own
header says (a download or copy that did not finish)" when a shard is partial,
which is a different root cause from the unsupported-family refusal (same code).
Before `strata launch` on any multi-shard GGUF, verify EVERY shard against the
repo's `SHA256SUMS` (exact match) and confirm each file size equals the manifest
`siblings[].size`; if one shard fails, re-download only that shard with `curl
-fsSL --retry 3 -C -` (resume) rather than re-pulling the whole model. A check
that passes on the folder listing alone is not enough — sizes can look right
while one shard is short of its header.

## Large-model download routing

If the direct Hugging Face download on the target host is very slow (e.g.
~2 MB/s) while another host you control reaches HF at ~200 MB/s, download on the
fast host and `scp` to the target (~185 MB/s in practice). Always verify the
artifact against the repo's published `SHA256SUMS.txt` (exact match) after the
transfer — byte-exact confirmation is cheap and free credibility.

- **Do not guess the file path inside an HF repo — ask the API first.** Repo
  layouts differ: some put quants under a subdir (`IQ2_XS/`, `IQ3_S/`), others
  put every quant at the repo root. A guessed `.../resolve/main/IQ2_XS/<file>`
  URL returns 404 and wastes a full download cycle. Before constructing resolve
  URLs, fetch `https://huggingface.co/api/models/<owner>/<repo>` and read the
  `siblings[].rfilename` list for the exact quant filenames (also confirms the
  required shard count, e.g. `-00001-of-00002.gguf`).

## Where the model catalog lives (what the app's dropdown suggests)

The app/\"strata launch\" model picker and its \"fits this PC\" suggestion come from
**setup.py's `MODELS` / `FAMILIES` tables** in the control package (model quant
sizes: `download_gb`, `ram_gb`, `expert_bytes`), plus `data/gguf_fingerprints.json`
(hf repos, shard names, byte sizes). The signed feed's `models` member adds new
models, cached at `<components>/.updates/feed-models.json`. To answer \"what does
Strata recommend for this machine\" without guessing: grep `setup.py` for the
family (`FAMILIES`) and the quant id in `MODELS`, then pull exact file names from
`gguf_fingerprints.json`. If the user reports a suggested model name (e.g. a
fine-tune variant), confirm it against these tables rather than assuming the
family you already have.

## "Is it smart" validation harness

When the benchmark is "can the model fix X correctly", build a deterministic
validator around the exact parser/version the task defines, and score attempts:

1. If the benchmark suite's fixture files are absent from the repo, reconstruct
   them from the spec text that describes them (the README's case descriptions
   are the authoritative spec).
2. Prompt the model to diagnose and emit a corrected artifact, extract the
   candidate from the response (` ```mermaid` block or equivalent), validate it
   with the task's parser.
3. Allow retries with error feedback (max ~3), recording attempts + solved
   count per case; a case is solved when the validator passes.

Mermaid-validator implementation notes (mermaid@10.x):
- mermaid >= 10 is **ESM-only** — `require('mermaid')` gives `{default}`; use
  a `.mjs` file with `import mermaid from 'mermaid'`.
- It needs DOM globals: give jsdom `window`/`document`/`navigator` via
  `Object.defineProperty` (Node 26 has a read-only global `navigator` getter,
  plain assignment throws).
- Give `DOMPurify` a window, or parse fails with `DOMPurify.sanitize is not a
  function`.
- Support reading the diagram from stdin when arg is `-` so the harness can pipe
  candidates without temp files.
