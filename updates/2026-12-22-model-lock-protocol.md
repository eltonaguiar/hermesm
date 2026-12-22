# 2026-12-22 — Model-lock protocol for gx10 local models, and an honest AI status

## What was wrong

1. **No lease on local model access.** Ten `flock` locks exist on gx10, one per cron job, but
   none covers model inference. Two agents asking gx10 for the same model serialise behind
   `OLLAMA_NUM_PARALLEL` (per-model, effectively 1 on this box) and the second caller looks
   hung. Nothing recorded *who* was using a model, so a stuck caller was indistinguishable
   from a slow one.
2. **The Linux section of `ai_status.py` hid the two local models entirely.** The two
   `llama-server` instances on gx10 (`:8081` LoRA build, `:8082` speculative-draft build) were
   not probed, because the remote port list did not include them and the generic probe uses
   `/`, which llama.cpp answers with 404. They read as absent, so the menu showed only Ollama
   and OpenMausBot.
3. **A misleading URL.** OpenMausBot was printed as `http://192.168.2.52:8801`, but `ss -ltn`
   shows it bound to `127.0.0.1:8801`. That address is not reachable from Windows. The same
   is true of `:8081` and `:8082`; only Ollama (`:11434`) is bound to `0.0.0.0`.

## What changed

### gx10 — `~/bin/model-lock` (new)

`flock`-based single-writer lease per model, same pattern as the existing job locks.

```
model-lock status                      # every model: FREE/BUSY, holder seat, pid, age, command
model-lock try  <model> -- <command>   # non-blocking; exit 75 if busy
model-lock run  <model> [-w N] -- <command>
```

* Locks live in `/tmp/model-locks/<model>.lock` and are held by the kernel for the life of the
  command, so a crashed caller releases automatically.
* The `.holder` file is a human-readable label only and is never trusted as the lock —
  `status` asks the kernel with a non-blocking `flock`, so a stale label still reads FREE.
* It never starts, stops or unloads a model. It only gates callers.

### Windows — `maintenance/model_lock.py` (new)

Runs the request **on gx10 under the lease**, so the lock covers the whole request rather than
just its setup. Deliberately conservative: `--wait` defaults to 0, so the Windows side fails
fast instead of queueing behind someone else's generation, because this machine runs a lot of
local AI work that must not be stalled.

```
python maintenance/model_lock.py status
python maintenance/model_lock.py call arith "…"        # gx10:8081
python maintenance/model_lock.py call draft "…"        # gx10:8082
python maintenance/model_lock.py call granite4:micro "…"  # Ollama tag
python maintenance/model_lock.py run arith -- nvidia-smi -L
```

The JSON payload is base64-encoded and decoded remotely, so no quoting layer
(Python → ssh → bash → curl) can mangle it. Exit 75 means the model was already held and
nothing was sent.

### `maintenance/ai_status.py` (option 15)

* Probes `:8081` and `:8082` on `/health` (llama.cpp returns 404 on `/`, which is why they
  previously looked dead) and prints each server's base URL, model id and the exact `ssh -L`
  tunnel needed to reach it from Windows.
* Labels Ollama as LAN-reachable and the other two as loopback-only.
* Fixes the OpenMausBot URL to `127.0.0.1:8801` and says it is not reachable from Windows.
* Adds a **MODEL LOCKS** line: `none held` when free, otherwise the full lock board with
  holder and age.

## How it was verified

* Unit of the mechanism, on gx10: holder takes the lock for 5 s; `status` shows
  `arith BUSY test-seat 1s sleep 5`; a second `try` exits 75; `run -w 2` exits 75 after the
  timeout; after release, `status` shows FREE.
* End to end from Windows: `call arith` returned `LOCK OK` through `:8081`; `call granite4:micro`
  returned `TAG OK` through `:11434`.
* Contention from Windows: with `arith` held by `contention-test`, the call returned **exit 75
  in 0.6 s** naming the holder and sent nothing; after release the same call returned
  `FREE AGAIN`.
* `ai_status.py` re-run: shows both `llama-server` entries as `up` with correct model ids and
  tunnel commands, `MODEL LOCKS none held`, OpenMausBot as loopback-only.

## Notes / limits

* Lock names are free-form (`arith`, `draft`, an Ollama tag). Anyone can invent a name and
  bypass the lease — this is a convention with teeth only if callers use it.
* The lease does not know about models loaded by something else entirely (e.g. a chat UI
  pointing straight at `:11434`). It coordinates cooperating agents, not the kernel.
* Ollama numbers quoted in the earlier COMS note are documented defaults; nothing here
  benchmarks this card's eviction behaviour.
