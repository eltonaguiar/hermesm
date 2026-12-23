---
name: omp
description: "Use when omp needs a local gx10 model: lease, endpoints."
version: 1.0.0
author: Hermes Agent
license: MIT
metadata:
  hermes:
    tags: [local-models, gx10, ollama, llama.cpp, model-lock, inference]
    related_skills: [coms, agent-cli-dispatch, model-warm-pool, freellmapi]
---

# omp: use the local AI on gx10

## When to use this

Use a gx10 local model instead of a cloud provider when the task is:

- Private: content must not leave the LAN (keys, logs, credentials-adjacent text).
- Free-margin: the cloud routers are 429ing and you need an answer now.
- Bulk and boring: classification, extraction, summarising many small chunks, drafting labels.
- Offline-proof: the work must not depend on an API key existing.

Do NOT use a local model to decide something money-facing on its own, to review its own
trainer's output as if independent, or to judge long/nuanced reasoning where a frontier
model is the point.

## The three endpoints (verified 2026-12-22)

| alias | endpoint | model id to send | notes |
|---|---|---|---|
| `arith` | `http://127.0.0.1:8081/v1` | `/home/eaguiar2015/build/gguf/qwen3-4b-instruct-q4km.gguf` | qwen3-4b + 2 arithmetic LoRAs, 32768 ctx, 0.6b draft |
| `draft` | `http://127.0.0.1:8082/v1` | `/home/eaguiar2015/build/gguf/qt/qwen3-4b-q4_k_m.gguf` | qwen3-4b + 0.6b speculative draft, only 4096 ctx |
| any tag | `http://192.168.2.52:11434/v1` | the tag itself, e.g. `granite4:micro` | Ollama; the ONLY endpoint bound 0.0.0.0 |

Ollama tags currently present: `granite4:micro`, `granite4:micro-omb-64k`, `gemma3:1b`,
`gemma3:1b-omb-32k`, `qwen3:4b-instruct-2507-q4_K_M`, `qwen3:0.6b`, `qwen3-coder:30b-top6`.

**Naming rules, measured:** Ollama routes on the tag, so it must match exactly. llama.cpp does
not route on the name at all - sending `"model":"anything-i-like"` to :8081 returns a normal
completion and echoes the loaded gguf path. The port selects the model.

**Reachability:** :8081, :8082 and :8801 are loopback-only on gx10. Only :11434 is on the LAN.
From another machine, tunnel first:

```bash
ssh -L 8081:127.0.0.1:8081 eaguiar2015@gx10-c9b9.local   # or 192.168.2.52
```

## Always take the lease

Several agents share this GPU and Ollama serialises per model (`OLLAMA_NUM_PARALLEL` is
per-model), so a second caller on the same model looks like a hang. `~/bin/model-lock` gives
one writer per model and records who holds it.

```bash
model-lock status                      # FREE/BUSY per model, holder seat, pid, age, command
model-lock try  <model> -- <cmd>       # non-blocking; exit 75 if held
model-lock run  <model> [-w N] -- <cmd>
```

Rules that matter:

- The lock is an `flock` held for the life of the command, so a killed caller releases it.
- `.holder` is a label for humans and is NEVER the lock; `status` asks the kernel, so a stale
  label still reads FREE. Never "clean up" a lock file by hand.
- It never starts, stops or unloads a model. It only gates callers.
- Do not invent a second locking scheme. One convention, or nobody can reason about the GPU.
- Use names that mean the model: `arith`, `draft`, or the Ollama tag.

## The wrapper (works; use it instead of raw curl)

`scripts/gx10_ask.sh` takes the lease, builds the JSON, calls the right port, prints only the
assistant text.

```bash
# on gx10 (copy the script there once)
scp scripts/gx10_ask.sh eaguiar2015@gx10-c9b9.local:/tmp/ && ssh eaguiar2015@gx10-c9b9.local 'chmod +x /tmp/gx10_ask.sh'

MAXTOK=200 /tmp/gx10_ask.sh arith "Summarise these log lines in one sentence: ..."
MAXTOK=64  /tmp/gx10_ask.sh granite4:micro "Classify as BUY/HOLD/SELL: RSI 71, price above 200dma"
WAIT=30     /tmp/gx10_ask.sh draft "..."      # wait up to 30s for the lease instead of failing
```

Env: `MAXTOK` (default 256), `TEMP` (0.2), `WAIT` (0, fail fast), `TIMEOUT` (300s).
Exit codes: `0` ok, `75` model busy and nothing sent, `1` the call failed, `2` bad usage.

From Windows, do not run the bash wrapper - use the client that leases on gx10 instead:

```powershell
python C:\Users\zerou\hermesm\maintenance\model_lock.py call arith "..."
python C:\Users\zerou\hermesm\maintenance\model_lock.py call granite4:micro "..."
python C:\Users\zerou\hermesm\maintenance\model_lock.py status
```

Windows is intentionally timid (fail-fast, no queueing) because that box already runs a lot of
local AI work. Treat Windows as a later phase; do not add load there without a reason.

## Picking a model

- Needs to follow arithmetic / structured formats (`arith` training): use `arith` (:8081).
- Quick draft, labels, short rephrasing: `draft` (:8082) - but it has only 4k context, so
  anything longer than a few pages will be truncated or rejected.
- Long context, tool-calling style chat, or a bigger model: an Ollama tag
  (`qwen3-coder:30b-top6` is 18 GB and fits in the 121 GiB unified memory, but loads slowly the
  first time and evicts smaller models).
- Vision: `qwen2.5vl:7b` is configured in Hermes as the auxiliary vision provider on
  `192.168.2.52:11434`.

## Pitfalls

1. **4k context on :8082.** A long prompt silently truncates. If the answer looks like it
   ignored half the input, that is why - move to `arith` or an Ollama tag.
2. **First call is slow.** Ollama loads the model on demand and keeps it 5 minutes after the
   last request. A cold 30B can take a while; the GPU idles at ~12 W until it starts.
3. **Empty replies are real failures.** A model that returns "" is not a model you can trust
   with a retry loop; switch model rather than re-asking the same one.
4. **Do not parallelise across the same model.** Two calls to `arith` at once queue behind each
   other; take the lease or fan out across *different* models.
5. **Never treat a local-model answer as verified fact.** It is a second opinion at best; cite
   the file, command or URL you checked, not the model.
6. **CRLF kills the shebang.** If you copy this script out of a Windows checkout or write it
   with a Windows editor, the first line becomes `#!/usr/bin/env bash\r` and gx10 answers
   `/usr/bin/env: 'bash\r': No such file or directory` (exit 127). Strip the CRs before you
   ship it: `sed -i 's/\r$//' gx10_ask.sh`, or copy from the skill directory as-is.
7. **Never pipe the leased call into a parser.** `model-lock run ... | python3 -c ...` under
   `set -o pipefail` reports the parser's exit 1 on empty input instead of the lease's 75, so a
   busy model looks like a broken call. Redirect curl to a file, keep `rc=$?` from the lease,
   then parse. Callers branch on 75 (retry another model) vs 1 (real failure) — collapse them
   and the lease stops being useful.
8. **One canonical copy of the wrapper.** Keep `scripts/gx10_ask.sh` as the source of truth and
   copy it outward; a second hand-edited copy elsewhere silently drifts (the two differed by a
   header block and the `$HOME` quoting). Compare sha256 before claiming two copies agree.

## Verify before you trust it

```bash
ssh eaguiar2015@gx10-c9b9.local 'curl -s http://127.0.0.1:8081/health; echo; ollama ps'
MAXTOK=10 /tmp/gx10_ask.sh arith "Reply with exactly: OK"        # expect exactly: OK
```

If `model-lock status` shows BUSY with a stranger's seat and an age in the hundreds of
seconds, it is a real long generation - pick another model or `WAIT`. If the age is absurd and
the pid is dead, `flock` will already have released it and `status` will read FREE; do not
remove lock files to "fix" it.

## Reporting local-AI status to this user

Elton's bar for a status report is "clear enough to paste into a terminal": every claim carries
- **the exact base URL** (`http://127.0.0.1:8081/v1`, not "the llama port"),
- **the model naming rule for that endpoint** (llama.cpp: the port picks the model, the name is
  a label; Ollama: the tag must match exactly), and
- **a copy-pasteable sample call** (`curl ... -d '{...}'`).

Before calling any status line accurate, probe the live box: `/health` for llama.cpp, `/` for
Ollama, `ss -ltn` for bind addresses. Two real defects came from skipping that — llama.cpp
404s on `/` so it read as down, and a loopback-only service was printed with the LAN IP.

Longer-form docs live in the repo, not in chat: `docs/local-ai/` in `eltonaguiar/hermesm`
(protocol, endpoints, concurrency research). Update those when the facts change.
