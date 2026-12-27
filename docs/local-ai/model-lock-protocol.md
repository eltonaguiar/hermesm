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

The **Windows Ollama (127.0.0.1:11434) has no lease**. What it has is observation:
`python maintenance/model_lock.py loaded` reports, per reachable server, which models are
resident (size in VRAM, context, runner, `expires_at` from keep_alive) and, on Windows, which
PIDs currently hold connections to :11434 (server + callers, by process name). That is the
whole reservation record there is: a warm model plus a connected process plus its expiry.

Rules for cooperating without a lease on Windows:

- Check `loaded` before pulling a model into memory; do not load a second big model while one
  is resident - VRAM is the limit.
- `expires_at` is when Ollama unloads it. A listed model IS warm; an empty list means nothing
  is resident.
- Never `ollama stop` a model you did not load - it evicts someone's warm model mid-task.
- If the model you need is in use, wait for `expires_at` or use a smaller tag; there is no
  queue to join.
- `OLLAMA_MAX_LOADED_MODELS` / `OLLAMA_NUM_PARALLEL` change behaviour for everyone: person
  decision, not an agent edit.

```powershell
python maintenance/model_lock.py status
python maintenance/model_lock.py loaded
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

## Where the tool comes from (verified 2026-12-27)

- Deployed: `~/bin/model-lock` on gx10, from `eltonaguiar/AI_MENU` commit `8b9e90c`.
- Source copy: `~/wt-vintage-generalise/tools/model_lock.sh` (worktree only, not in the main tree;
  differs from the deployed copy only in the tool-name comments).
- Tests: `~/wt-vintage-generalise/tests/test_model_lock.py` (5 passing on gx10).
- Write-up: `~/wt-vintage-generalise/updates/2026-12-22-ai-menu-local-bridge-and-sharing.md`.

## It is a cooperative lease - what bypasses it

- The LAN bridge `:8000 -> :8081` does not check the lease, and neither does a caller pointed
  straight at `:11434`. Skipping model-lock "because it works anyway" is the bypass.
- Older, narrower guards still exist: `swarm_runs/.model_grill.lock`
  (`tools/model_grill_sequential.py`: one model at a time, `ollama stop`, hard timeouts) and
  `keep_alive=0` sequential loading in `tools/local_model_fanout.py` / `tools/local_swarm_review.py`.
  The job-level convention is `flock -n /tmp/<resource>.lock <command>`.

## Prompt for an AI agent (copy-paste)

Hand this to an agent before it is allowed to call a local model. `hermesm model-lock reference`
prints the same text, and `--json` carries it under `agent_prompt`.

```
You may call a local model on gx10. If the model-lock lease is available on that host
(check: ssh <gx10> 'test -x ~/bin/model-lock && echo yes'), you MUST use it:
- Take the lease before calling: model-lock try <model> -- <command>  (non-blocking).
- Exit 75 means someone else is generating on that model. Pick another model or report the
  conflict. Do NOT retry in a loop and do NOT start the same request twice.
- If waiting is genuinely right: model-lock run <model> [-w N] -- <command>.
- From Windows: python maintenance/model_lock.py call <model> "prompt"  (fails fast on 75)
  or run <model> -- <remote command>.
- Keep the whole request inside the lease (it runs on gx10), so the lock covers generation,
  not just setup.
- Read model-lock status before retrying. Never delete /tmp/model-locks/*, never lock under
  another model's name, and do not bypass the lease by calling :11434 directly while it exists.
- If model-lock is NOT installed on the host, proceed without it and say so - do not invent a
  second locking scheme.
```

## Known limits

1. Killing only the wrapper leaves the payload holding the inherited fd, so the lease stays held
   while a request is still in flight. That is intended; kill the process group to release a
   genuinely dead caller.
2. The lease coordinates cooperating agents, not the kernel: a chat UI talking to Ollama
   directly will not appear as a holder.
3. Free-form names mean a caller can invent a name and bypass the lock. One convention, or
   nobody can reason about the GPU.
