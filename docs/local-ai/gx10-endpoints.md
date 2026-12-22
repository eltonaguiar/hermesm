# gx10 local model endpoints (verified 2026-12-22)

## What is running

| Service | Bind | Notes |
|---|---|---|
| `ollama serve` | `0.0.0.0:11434` | the only LAN-reachable endpoint. `OLLAMA_ORIGINS=*`, ctx 16384, `OLLAMA_LLM_LIBRARY=cuda_v13`. `NUM_PARALLEL`, `MAX_LOADED_MODELS`, `MAX_QUEUE` all unset = defaults. |
| `llama-server` | `127.0.0.1:8081` | `qwen3-4b-instruct-q4km` (2.4 GB) + 0.6b draft + 2 arithmetic LoRAs, ctx 32768 |
| `llama-server` | `127.0.0.1:8082` | `qwen3-4b-q4_k_m` + 0.6b draft, ctx 4096 |
| LiteLLM (`freellm-proxy.service`) | `127.0.0.1:4001` | proxy, not a model |
| OpenMausBot | `127.0.0.1:8801` | loopback only — the old status line printed the LAN IP for this, which was wrong |

Hardware: NVIDIA GB10 (Grace Blackwell), 121 GiB unified memory, ~73 GiB available. Model files
are small (2.4 GB + 0.5 GB draft), so **both llama-servers fit side by side**; memory pressure is
not the reason calls collide.

## How to call

Ollama — LAN, tag must match exactly:

```bash
curl -s http://192.168.2.52:11434/v1/chat/completions \
  -H 'Content-Type: application/json' \
  -d '{"model":"granite4:micro","messages":[{"role":"user","content":"say OK"}],"max_tokens":8}'
```

llama.cpp — loopback; from another machine tunnel first:

```bash
ssh -L 8081:127.0.0.1:8081 eaguiar2015@gx10-c9b9.local
curl -s http://127.0.0.1:8081/v1/chat/completions \
  -H 'Content-Type: application/json' \
  -d '{"model":"/home/eaguiar2015/build/gguf/qwen3-4b-instruct-q4km.gguf","messages":[{"role":"user","content":"say OK"}],"max_tokens":8}'
```

:8082 is the same shape with
`/home/eaguiar2015/build/gguf/qt/qwen3-4b-q4_k_m.gguf`.

## Naming — measured, not assumed

- **Ollama routes on the tag.** `granite4:micro` works; a wrong tag 404s.
- **llama.cpp does not route on the name at all.** Sending `"model":"anything-i-like"` to :8081
  returned a normal completion and echoed the loaded gguf path. The **port** selects the model.
- `/health` returns `{"status":"ok"}` on llama.cpp; `/` returns 404. Probe the right path or a
  live server looks dead (this is exactly the bug that hid both servers from the status menu).

## Tags currently installed

`granite4:micro`, `granite4:micro-omb-64k`, `gemma3:1b`, `gemma3:1b-omb-32k`,
`qwen3:4b-instruct-2507-q4_K_M`, `qwen3:0.6b`, `qwen3-coder:30b-top6` (18 GB).

Aux vision uses `qwen2.5vl:7b` on `192.168.2.52:11434` through the vision path, not
`chat/completions`.

## Verify

```bash
ssh eaguiar2015@gx10-c9b9.local \
  'curl -s http://127.0.0.1:8081/health; echo; ollama ps; ss -ltn | grep -E "8081|8082|11434"'
```
