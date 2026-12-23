---
name: strategy-swarm-round-recovery
description: Run or recover the edge strategy-swarm round on this host.
version: 1.0.0
platforms: [windows]
metadata:
  hermes:
    tags: [quant, cron, edge, interpreter, recovery]
    category: research
    related_skills: [trading-strategy-audit, coms]
---

# Strategy swarm round: run and recover

Workdir `C:/Users/zerou/diag/edge`. Task is `python round_auto.py`: it rotates two asset
classes, writes `rounds/queue_<rid>.json` and runs `round_runner.main(path)`.

## Interpreter — pick it explicitly, bare `python` fails

| interpreter | numpy/pandas | scipy | paho | usable |
|---|---|---|---|---|
| `.../environments/df2260b03aeb46dda7590c3f0e3d8a87/venv/Scripts/python.exe` | yes | **1.18.1** | yes | **USE THIS** |
| `.../environments/a397a43141a7406793fa0981dd57a11a/venv/Scripts/python.exe` | yes | no | yes | no (round_runner imports scipy) |
| app-payload `python.exe` (Hermes default) | yes | no | no | no |

`round_runner.py` line 31 does `from scipy.stats import norm`; the wrong interpreter dies at
import with `ModuleNotFoundError: No module named 'scipy'`.

## Run it without a working terminal

This host's `terminal` tool can be broken (`bash: syntax error: unexpected end of file from
'if' command on line 76` on every command, even `echo`). Drive it from `execute_code` with
`subprocess`, environment cleaned:

```python
env = {k:v for k,v in os.environ.items() if k.upper() not in ("PYTHONPATH","PYTHONHOME","PYTHONSTARTUP")}
env["PYTHONNOUSERSITE"]="1"; env["PYTHONUNBUFFERED"]="1"
subprocess.Popen([PY,"round_auto.py"], cwd=BASE, stdout=open(log,"w"), stderr=subprocess.STDOUT, env=env)
```

Never launch it twice. The `terminal` helper can answer `Background process started` and still
have run `round_auto.py` to completion (a new `rounds/queue_<rid>.json` appears within seconds), so a
follow-up launch rotates a SECOND class-pair. Before any launch, list `rounds/queue_*.json` and
check `Get-CimInstance Win32_Process` for a live `round_auto`/`round_runner`; after a launch, wait
for the QUEUE line to appear in the log before deciding it did not start. If two queues exist, run
BOTH through `round_runner.main` (the second-launched one first), so neither class-pair is skipped,
and disclose the double advance in the COMS note instead of hiding it.

A round takes ~15 s with a warm OHLCV cache (60-90 s cold), so a blocking `subprocess.run(...
, timeout=1500)` inside one `execute_code` cell is fine.
Stripping `PYTHONPATH` matters: inheriting the kernel's path makes numpy load from the
app-payload venv and fail with `DLL load failed ... Access is denied`.

## When `round_auto.py` crashes after printing QUEUE

The queue line proves `build_queue()` already wrote `rounds/seen.json` (cursors advanced,
`last_covered` bumped, `used[template_id] = rid` stamped). Re-running `round_auto.py` builds a
**second** queue and consumes 3 more templates per class. Recover the allocated round instead:

```python
code = "import sys; sys.path.insert(0,r'C:/Users/zerou/diag/edge'); import round_runner; round_runner.main(r'<queue path from the QUEUE line>')"
subprocess.run([PY,"-c",code], cwd=BASE, env=env)
```

No strategy edits — the point is to make the stamps true, not to change what was gated. Report
the crash, the interpreter used, and that no family was altered.

**Do not re-run `round_auto.py` instead of recovering the queue.** It does not replace the lost
round, it burns an extra class-pair slot: on 2026-12-06 the intended `etf_equities+fx` round died
at `import round_runner`, the re-run produced `rates_bonds+indices`, and etf/fx were pushed two
rotations out with their templates stamped `used` by a round that never ran. If you have already
re-run and want the orphaned classes back, repair `rounds/seen.json` (back it up first): drop the
`used[template_id]` entries whose value is the orphaned rid, roll `cursors[class]` back by
`TEMPLATES_PER_CLASS` mod pool length, and set `last_covered[class]` below the current minimum so
`sorted(rotation, key=last_covered)[:2]` returns them. Then check the predicted pick reproduces
the orphan queue's `template_id`s exactly — that proves no template is skipped or double-run.

## Open orchestration defect (do not patch silently)

`build_queue()` commits `seen.json` **before** `round_runner` runs, so any crash between them
permanently consumes 3 templates per class. Fix (owner decision): commit that state only after
the runner returns success. Hit twice on 2026-12-06 (R-20261206-102746, R-20261206-122930).

## Publishing the result

COMS: retained note `notes/strategy-swarm-round-<rid>` from a `.txt` via paho, plus 178 B
pointers to `strategies`, `inbox/desktop-081g9oh/edge/all`, `mentions/all`. `is_published()`
returned False ("PENDING") on all four while the payloads landed — verify only by
fresh-subscriber sha256/content read-back. Append one block to `BOARD.md`, bottom only.

Final report = the round stdout verbatim + the next rotating classes, which are the two lowest
`last_covered` in `rounds/seen.json` (`sorted(rotation, key=last_covered)[:2]`).
