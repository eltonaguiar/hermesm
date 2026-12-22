# Model-lock: one writer per local model

## The problem it solves

gx10 runs ten `flock` locks, one per cron job, so no two jobs collide over shared state. None of
them covered **model inference**. Two agents asking gx10 for the same model therefore serialise
behind Ollama's per-model parallelism (`OLLAMA_NUM_PARALLEL` is per model, and on a card that
cannot hold several copies it degrades to 1), and the second caller looks hung. Nothing recorded
*who* was using a model, so a stuck caller and a slow one were indistinguishable.

## The lease

`~/bin/model-lock` on gx10. Same `flock` pattern as the job locks, applied to inference.

```bash
model-lock status                      # every model: FREE/BUSY, holder seat, pid, age, command
model-lock try  <model> -- <command>   # non-blocking; exit 75 if busy
model-lock run  <model> [-w N] -- <command>
```

- Locks live in `${MODEL_LOCK_DIR:-/tmp/model-locks}/<model>.lock` and are held by the kernel for
  the life of the command, so a killed caller releases automatically.
- `<model>.holder` is a human-readable label and is **never** trusted as the lock. `status` asks
  the kernel with a non-blocking `flock`, so a stale label still reads FREE. Never delete lock
  files by hand to "fix" a BUSY reading.
- It never starts, stops or unloads a model. It only gates callers.
- Names are free-form: `arith`, `draft`, or the Ollama tag itself. The convention only has teeth
  if callers use it — anything pointed straight at `:11434` bypasses the lease.
- Exit codes: `0` ran, `75` already held (nothing was sent), `3` no `flock(1)` on the host,
  `2` bad usage.

## Why `-n` and a short wait, not a queue

The point is to make contention *visible* rather than to hide it. A caller that gets 75 can pick
another model or report a real conflict; a caller that silently queues for 90 seconds just looks
broken. `-w N` exists for the cases where waiting is genuinely the right answer.

## Windows

`maintenance/model_lock.py` in hermesm leases **on gx10** and runs the request there, so the
lease covers the whole call rather than just its setup. `--wait` defaults to 0: it fails fast
instead of queueing, deliberately, because the Windows box already carries a lot of local AI
work. Windows is a later phase.

```powershell
python maintenance/model_lock.py status
python maintenance/model_lock.py call arith "..."
python maintenance/model_lock.py call granite4:micro "..."
python maintenance/model_lock.py run  arith -- nvidia-smi -L
```

The JSON payload is base64-encoded and decoded remotely, so no quoting layer
(Python → ssh → bash → curl) can mangle it.

## Verified 2026-12-22

- Holder takes the lease → `status` shows `arith BUSY test-seat 1s sleep 5`.
- Second `try` → exit 75 immediately; `run -w 2` → exit 75 after ~2 s.
- After release → `status` shows FREE and the call succeeds.
- Windows client: `call arith` → `LOCK OK` via :8081; `call granite4:micro` → `TAG OK` via :11434.
- Contention from Windows: with `arith` held, the call returned exit 75 in 0.6 s naming the
  holder and sent nothing; after release it returned `FREE AGAIN`.
- `tests/test_model_lock.py` → 5 passed on gx10 (skipped where `flock` is absent, e.g. Git-bash).

## Known limits

1. Killing only the wrapper leaves the payload holding the inherited fd, so the lease stays held
   while a request is still in flight. That is intended; kill the process group to release a
   genuinely dead caller.
2. The lease coordinates cooperating agents, not the kernel: a chat UI talking to Ollama
   directly will not appear as a holder.
3. Free-form names mean a caller can invent a name and bypass the lock. One convention, or
   nobody can reason about the GPU.
