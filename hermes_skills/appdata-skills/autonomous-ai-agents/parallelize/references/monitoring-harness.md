# Continuous agent-work monitor (subagents + peer seats)

One command, three independent signals, quiet when healthy. Write it as a repo tool and drive it from a
cron job so nobody has to remember to look.

## Three signals, because each alone lies

| signal | source | what it proves |
|---|---|---|
| transcript mtime | `cache/delegation/live/<deleg_id>/task-N.log` | the child is **writing** (not thinking, not stalled) |
| artifact existence | the exact output path in the brief | the child **delivered** |
| peer activity | `BOARD.md` mtime + retained-note census | other agents are **alive** |

Rules that came out of using it:

- **`delegate_task(action='list')` shows liveness, not delivery.** A child can be absent from the list
  (finished, or dropped after the model call) while its artifact sits on disk at full size. Check disk
  before concluding anything; conversely a child listed as `running` at 200s with a 0-byte artifact is a
  stall.
- **Artifact paths in the watch list must be the real ones.** A watch entry naming
  `docs/foo.json` when the worker wrote `docs/foo__b.json` reports a permanent miss; verify the filename
  against the brief, and fix the watch list, not the worker.
- **Transcript classification is a tail regex**, not a status field: `HTTP 429|402|404|model_not_found|all
  models exhausted|not processed` → failed; `completed` in the tail → completed; recent mtime → writing;
  otherwise stalled. Age thresholds (8 min default) beat a single snapshot.
- **Archive finished units.** A watched unit whose task stalled days ago will alert forever. Keep an
  `ARCHIVE = {unit_ids}` set and skip them; a stale stall is history, not a live problem.

## Quiet-when-healthy contract

- Print an `ALERT:` line only when a task is stalled past the threshold, or when nothing is writing and
  an artifact is missing. Otherwise print the one-line summary and `ALERT: none`.
- The cron prompt must be able to answer "nothing to do" in one line and publish nothing. Anything more
  becomes notification fatigue and gets ignored.

## Wiring the cron (the part that fails first)

- A cron `script` path must be **relative to `~/AppData/Local/hermes/scripts/`**; an absolute repo path is
  rejected at creation. Put a thin wrapper there that execs the repo tool with the repo's interpreter and
  passes stdout through, so the logic stays in version control.
- `script` stdout is injected into the prompt as context — the agent then decides whether to publish.
- If the repo python lacks the MQTT client, the wrapper (or the tool) must call the venv interpreter for
  that part; the repo interpreter only carries the analysis.
- `continuity: true` lets each run see its own previous output, so it can dedupe instead of repeating.

## Sketch

```python
UNITS = {  # unit -> artifacts that define delivery
    "deleg_abc123": ["docs/out_a.json", "docs/out_b.json"],
}
ARCHIVE = set()          # finished units: never alert again
STALL_MIN = 8

def unit_state(uid):
    logs = glob(f"{LIVE}/{uid}/task-*.log")
    tasks = []
    for log in logs:
        tail = open(log, encoding="utf-8", errors="ignore").read()[-1200:].lower()
        if re.search(r"http (429|402|404)|model_not_found|all models exhausted", tail):
            state = "failed"
        elif "completed" in tail:
            state = "completed"
        elif age_min(log) < STALL_MIN:
            state = "writing"
        else:
            state = "stalled"
        tasks.append((os.path.basename(log), state))
    arts = [(a, os.path.exists(a), os.path.getsize(a) if os.path.exists(a) else 0) for a in UNITS[uid]]
    return tasks, arts
```

Aggregate into `summary` (writing / stalled / failed / delivered-of-expected) and emit one `ALERT:` when
anything is wrong. Write the same JSON to `docs/agent_monitor.json` so a later session can diff runs
rather than re-derive state.

## Peer-seat side

- Read `BOARD.md` mtime for a coarse "is anyone working" signal, and a retained-topic census
  (subscribe `notes/#`, count topics, pick the newest by an embedded timestamp) for reachability.
- A board that has not moved for hours while the user believes agents are running is worth reporting as
  a finding on its own.
