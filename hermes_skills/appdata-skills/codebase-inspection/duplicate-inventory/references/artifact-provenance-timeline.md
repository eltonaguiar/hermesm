# Provenance over time: generations, build stamps, shape

Four layers, each answering a question the layer below cannot. Build them in this order; each one exists because the
previous one produced a false green.

## 1. The deployment timeline (a witness the recorder does not write)

A provenance record carries a digest and a timestamp, both written by the same program. If it measured the wrong file it
also stamped the moment of the wrong measurement, so a fabrication and an honest record can look identical. The
timeline is the independent record.

```
{"schema": "deploy_generations/v2",
 "started_utc": "...",
 "next_generation": 281,
 "scopes": {"host": {"<name>": {"generations": [{"generation": 1, "digest": "...", "size": 1270,
                                              "mtime": "...", "first_seen_utc": "...", "last_seen_utc": "..."}]}},
            "repo_tools": {"<relpath>": {...}},
            "repo_workflows": {"<relpath>": {...}}}}
```

Rules that matter:

- **Scopes, keyed by relative path.** A bare filename collides across directories. `host` = deployed scripts folder
  (filename is unique there), `repo_tools` = `tools/**/*.py`, `repo_workflows` = `.github/workflows/*.yml`, both by
  relative path.
- **Unchanged bytes refresh, they do not increment.** Look for the digest in that file's `generations`; on a hit update
  `last_seen_utc` and return. A generation means "these exact bytes were observed in place", nothing weaker.
- **`--sync` then `--check`.** `--check` names any live file whose digest is not on the timeline (`UNRECORDED`) and exits
  non-zero; the daily runs sync-then-check so the timeline stays current and an unrecorded deploy is visible the same day.
- **A tree generation names the whole state.** `sha256` over the sorted `scope:path:generation` triples, printed as one
  value. An artifact set can cite it instead of describing its inputs in prose.

### Joining records to the timeline

Order the tests by what the record can possibly mean:

| Test (in this order) | Verdict |
|---|---|
| `recorded_utc < timeline.started_utc` | `UNVERIFIABLE` — the witness did not exist |
| digest appears in that file's generations, record later than `first_seen_utc` | `ON_TIMELINE` |
| digest appears, record earlier than `first_seen_utc` | `PREDATES_DEPLOY` |
| digest appears nowhere | `NOT_ON_TIMELINE` — never a deployed state |

Exit non-zero only on `NOT_ON_TIMELINE`. The ordering is the point: judging pre-timeline records produced 54
"predates its own deploy" lines for records that were merely older than the witness, and a report that accuses everything
says nothing.

## 2. The build manifest (bind artifacts by hash, do not edit them)

A stamp written *into* a generated artifact is wiped by its renderer, and the artifact's own staleness check then fails —
the stamp is fighting the thing it describes. Keep a manifest beside the artifacts instead:

```
{"schema": "build_stamp/v1",
 "tree_generation": "<sha256>", "stamped_utc": "...", "max_generation": 303,
 "artifacts": {"docs/.../VERDICT.json": "<sha256 of the file as written>"}}
```

- `--write` syncs the timeline first, hashes each artifact, records the tree generation and the highest generation seen.
  Sync-first is not a convenience: the stamping tool is itself a tool, and a manifest taken without syncing accused it of
  staling its own build.
- `--check` syncs, then reports two different things: `TAMPERED` (an artifact's bytes are not what the build wrote — exit
  non-zero) and `STALE since build` with the files that moved after `max_generation` (report, do not fail: in a tree that
  changes constantly it would otherwise be red forever, and a permanently red check is ignored).
- Name the moved files by **monotone generation numbers above the recorded ceiling**. Timestamps fail on same-second
  edits and stored digest copies are one more fact to drift.

## 3. Self-healing (report, then repair)

Staleness that is only reported leaves published figures produced by code that no longer exists. When the stamp is
stale, run the builders in dependency order (verdict → momentum/status → page → memo), restamp, re-check:

- exit 0 when current or successfully rebuilt, printing `rebuilt after N file(s) moved (builders…)`;
- exit 9 only when a builder fails (name it and its first output line) or a mismatch survives the rebuild;
- a settled tree prints `artifacts are current - no rebuild needed`, so silence is the healthy state and the row stays
  readable.

## 4. The shape fingerprint (a rebuild may add, never silently subtract)

Hash checks cannot catch a renderer that stops emitting a section: the rebuild writes both the broken bytes and the
record of them, so the hash agrees. Fingerprint element *names*, never values:

- markdown: heading texts (`# …`, `## …`), count of table rows, count of bullets;
- JSON: every key path (`gate.status`, `momentum[].t`), plus `len:<key>` for each top-level list.

`losses(before, after)` reports a heading that vanished, a key path that vanished, a list or row/bullet count that
shrank. Additions are not reported — a rebuild may publish more. Capture `before` **before the first builder runs** and
compare after the last one, before restamping, so a hole is never recorded as the new truth.

A fingerprint cannot tell a dropped section from one replaced by a differently-titled section carrying the same facts.
It reports what left; deciding whether that was justified is a human or later-guard question — say so in the artifact.

## Proving each layer (all four need a scratch world)

A clean tree cannot demonstrate a failure it must catch. Each tool takes path overrides (`--timeline`, `--record`,
`--scripts`, `--root`) so the tests never point at the live tree:

| Case | Assertion |
|---|---|
| first sync | `N new`, one generation per file per scope |
| second sync, unchanged | `0 new` (refresh only) |
| unique edit | `1 new` and the tree generation changes |
| unrecorded live file | `--check` exits 9 with `UNRECORDED <file>` |
| record matching a generation | `ON_TIMELINE` |
| digest never deployed | `NOT_ON_TIMELINE`, exit 9 |
| record older than the timeline | `UNVERIFIABLE`, exit 0 |
| artifact edited, not rebuilt | `TAMPERED`, exit 9 |
| tool edited after build | `STALE since build` naming the file, exit 0 |
| builder truncated the memo | `SHAPE LOST` per heading/row/bullet, exit 9 |

Two test-design rules that cost real time here:

- **Simulate a change with a unique marker.** Re-appending a constant chunk reproduces bytes already on the timeline, so
  no generation is issued and the guard is right to say nothing changed. Assert separately that the planted edit changed
  the file's sha.
- **Force the precondition.** An end-to-end case that relies on the tree happening to be stale passes stand-alone and
  no-ops inside the daily (an earlier row just healed it). Write the stale marker yourself and restore it in `finally`.

## Rebuilding a guard into an existing framework

When the checker already exists, add a *kind*, not a parallel tool: implement the check, register it in the dispatcher,
extend the coverage function the inventory reads (coverage must be derived from the guard module — never a second list
that can drift), and add the spec entry naming the records and the fields it binds. Then mutate it: move one side and
require the guard to say which record moved alone.

Watch the path helper. One that splits `"files/tools/x.py/sha256"` on `/` breaks when a JSON key itself contains a slash —
the real structure is `files → "tools/x.py" → sha256`. Pass a list of keys (`["files", "tools/x.py", "sha256"]`) and
prefer the list form in the spec so the ambiguity cannot be recreated.
