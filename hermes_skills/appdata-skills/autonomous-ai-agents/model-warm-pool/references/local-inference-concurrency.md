# Local inference: who owns the GPU, and how to stop agents colliding

Applies when several agents (or scheduled jobs) share one machine's local models — Ollama, llama.cpp
`llama-server`, or a proxy in front of them. The failure is never "the model is down"; it is two callers
asking for different models on a card that can hold one, so each request evicts the other's weights and
every caller pays a reload, or they queue behind `NUM_PARALLEL=1` and time out.

## 1. Find out what the protocol actually is before inventing one

This fleet's coordination layer is **advisory file locks, per resource, non-blocking**:

```bash
flock -n /tmp/<resource>.lock <command>
```

The lock filename *is* the resource and `-n` means a second caller exits immediately instead of queueing
(a cron job that overlaps silently skips, which is what you want for periodic work). Enumerate what is
protected before adding anything:

```bash
crontab -l | grep -c flock                 # how many jobs take a lock
ls -la /tmp/*.lock                        # live lock files, names are the resource map
```

What that pattern does **not** cover is model inference itself — jobs take locks, agents calling the GPU
do not. If the ask is "stop agents jamming the local models", the missing piece is in front of the model
server, not another cron lock.

## 2. Inventory the inference surface

```bash
pgrep -af 'ollama|llama-server|vllm'                       # every server, with ports and model paths
systemctl show ollama -p Environment | tr ' ' '\n' | grep -E 'NUM_PARALLEL|MAX_LOADED|MAX_QUEUE|KEEP_ALIVE'
ollama ps                                                 # what is resident right now
ss -ltn | grep -E ':11434|:8081|:8082'                     # BIND ADDRESS decides reachability
```

Also check the *clients*: `grep -n 11434 ~/AppData/Local/hermes/config.yaml` (or the fleet equivalent).
Several provider entries pointing at the same `base_url` are one process, one queue and one VRAM budget —
renaming them does not make them independent, and it is the most common source of "different providers
still block each other".

## 3. Why Ollama jams on defaults

| Knob | Default | Effect |
|---|---|---|
| `OLLAMA_NUM_PARALLEL` | auto, effectively 1 on a card that cannot hold copies | second request for the same model queues behind the first |
| `OLLAMA_MAX_LOADED_MODELS` | 3 x GPU count | exceeding VRAM unloads an idle model → the other caller's weights vanish, both pay a reload |
| `OLLAMA_MAX_QUEUE` | 512 | past it, new requests get HTTP 503 "server overloaded" — retrying makes it worse |

Parallelism is **per model**, not per server: `NUM_PARALLEL=1` still lets two *different* models run at
once, and it is precisely that which thrashes VRAM. Setting `MAX_LOADED_MODELS=1` bounds the damage.

Check the memory budget before diagnosing eviction: on a unified-memory box (e.g. GB10, ~121 GiB visible)
two 4B models at ~2.5 GB each coexist happily, so the jam is queueing, not eviction, and any advice that
starts with "evicting models" is wrong for that machine.

## 4. The modern fix: put a swapping proxy in front

`llama-swap` (mostlygeek/llama-swap) owns the child processes and serialises the GPU. Feature set from
its README: on-demand start per requested model, `ttl` auto-unload after idle, `unloadTimeout` for
graceful stops, `cmd`/`cmdStop` for Docker/Podman, `hooks` to preload at startup, `aliases`, per-request
`stripParams`/`setParams`, `concurrencyLimit` per model, and a `matrix` DSL for deliberate concurrency.
Callers see one OpenAI-compatible endpoint; nobody has to remember a lock.

Config mechanics that decide the migration:

- `proxy: http://127.0.0.1:8081` **fronts a process llama-swap does not own** — nothing restarts and no port
  is contested. `${PORT}` works in `model.proxy` as well as `model.cmd`.
- `cmd: |` makes llama-swap **own** the child, which is what enables `ttl` and `unloadTimeout`. Proxied
  servers are never auto-unloaded, so choose the trade deliberately.
- Adopt already-running servers (LoRA adapters, speculative-draft flags) by `proxy:` rather than rewriting
  them as `cmd:` — recreating their flag set is how you silently lose the LoRA or the draft model.
- `groups:` engine: members of a group, `swap: true` = one member at a time, `exclusive: true` = starting a
  member unloads every other group. `swap: false` keeps several resident at once, which is correct on a
  box with headroom.

Alternatives, in order of fit:

- **Tune Ollama** (no new software): `MAX_LOADED_MODELS=1`, `NUM_PARALLEL=2`, small `MAX_QUEUE`, plus a
  `KEEP_ALIVE` long enough that two agents' calls do not unload between them. Treat 503 as "busy, back off".
- **LiteLLM as the single front door**: per-deployment `rpm`/`tpm`, fallbacks, timeouts, Redis for shared
  counters across workers.
- **vLLM** where throughput matters: continuous batching plus `--max-num-seqs` bounds concurrency
  server-side, so the GPU multiplexes instead of swapping weights.
- **`flock` wrapper** for one-shot CLI callers that bypass the proxy:
  `flock -n -w 120 /tmp/model-$1.lock curl …`. Cheap belt-and-braces, never the only guard.
- **Cross-machine lease**: a Redis `SET NX PX` key or a retained MQTT topic carrying "in use by seat X
  until HH:MM" with a heartbeat. Design for the dead holder whose lease never expires.

## 5. Endpoint naming and probing (get this wrong and a live model reads as dead)

| Server | Base URL | Model field | Rule |
|---|---|---|---|
| Ollama | `http://host:11434/v1` | tag, e.g. `granite4:micro` | tag must match exactly; it routes on it |
| llama.cpp `llama-server` | `http://127.0.0.1:<port>/v1` | often the gguf **path** | one model per port; an unknown name is ignored and the loaded model answers |

- **Probe `/health`, not `/`.** `llama-server` answers `/` with 404 and `/health` with
  `{"status":"ok"}`; a status tool that probes `/` reports a running server as absent.
- **Bind address is reachability.** `0.0.0.0` is LAN-callable; `127.0.0.1` is not, no matter what host/IP a
  report prints. For loopback-only servers give the tunnel, not the address:
  `ssh -L 8081:127.0.0.1:8081 user@host`, then call `http://127.0.0.1:8081/v1`.
- **Quote-proof the payload across ssh.** Python → ssh → bash → curl mangles JSON four times. Base64 the
  body locally, `base64 -d` it into a remote temp file, and `curl --data-binary @file`.

## 6. If you do implement a lease, implement it like this

An `flock` lease per model name is enough for cooperating agents and costs nothing:

- Lock at `<dir>/<model>.lock`, held by the **kernel** for the life of the command, so a killed caller
  cannot leave a stuck lock behind.
- A `<model>.holder` file is a **label for humans only**. `status` must ask the kernel (non-blocking
  `flock`) so a stale label still reads FREE; never `test -f` the holder as the lock test.
- Exit **75 (EX_TEMPFAIL)** when busy and name the holder (`seat|pid|UTC|command`). Nothing is sent, so the
  caller can retry or fall back without side effects.
- Non-blocking by default. On a workstation that also runs interactive AI work, `--wait` must default to 0
  so a scripted call fails fast instead of queueing behind someone's long generation.
- **A remote caller should take the lease on the model's host and run the request there**, so the lock
  spans the whole request rather than just its setup.
- Killing only the wrapper leaves the payload holding the inherited fd, so the lease survives — correct
  while a request is in flight. Document it, and kill the process group to release a genuinely dead caller.
- **Never pipe the leased call into a parser.** `lease run … | python3 -c …` under `set -o pipefail`
  reports the parser's exit 1 on empty input, so "busy" arrives as "broken". Redirect to a file, `rc=$?`
  from the lease, then parse — callers branch on 75 vs 1.
- **Ship the wrapper LF-only.** A shebang written with CRLF makes the remote host answer
  `/usr/bin/env: 'bash\r': No such file or directory` (exit 127). `sed -i 's/\r$//'` before scp, and
  hash-compare the copies: two hand-edited copies drift within a session.
- Names are free-form, so this is a convention with teeth only while callers use it: anything pointed
  straight at the model port bypasses it. Say so instead of implying enforcement.

Working implementations in this fleet: `~/bin/model-lock` on the Linux host (`status` / `try` / `run`),
`maintenance/model_lock.py` in hermesm (Windows client: `status` / `call <alias|tag>` / `run`), and
`tools/model_lock.sh` in the AI_MENU repo with hermetic tests (payload `sleep`, `MODEL_LOCK_DIR`
redirected into tmp; skips where `flock` is absent, which is Git-bash).

## 7. Recommending this to the user

Say what was measured (processes, ports, env values, lock files) and what is documented defaults
(eviction behaviour) as two different things. A recommendation built on "the docs say 3 x GPUs" should be
labelled as such; only claim eviction or contention you actually observed. When you correct an earlier
claim, say so explicitly — a status tool that printed an unreachable LAN URL for a loopback service is a
correction worth naming, because the user acts on URLs.
