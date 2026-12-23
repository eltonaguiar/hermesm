# Editing and restoring `config.yaml` safely

`config.yaml` is the one file whose corruption takes the whole fleet down: every new session, cron tick and
delegation reads it, and a parse error is not loud — the gateway keeps running on the copy it already loaded,
so the damage only appears the next time something starts.

## Editing values

- **Quote any value that contains `: `** (colon followed by a space). An unquoted
  `description: ok - NOTE: needs tools` raises `yaml.scanner.ScannerError: mapping values are not allowed here`
  at that line, and a config that stops parsing is worse than a wrong value: `hermes chat` fails to start
  until someone notices. When appending a note to an existing description, wrap the whole value in double
  quotes or rewrite it with ruamel instead of concatenating text onto the line.
- **List entries have no dotted path**, so `hermes config set` cannot reach them
  (`delegation.backends.model_map.options[]`, `fallback_providers[]`). Edit those with a ruamel round-trip
  (keeps comments and key order); plain `yaml.safe_load` + `dump` rewrites the file and destroys both.
- **After every edit, re-parse and print the structural facts**: provider count, delegation-option count,
  `yaml.safe_load` result, and the specific keys you touched. A successful write is not a successful edit.
- **Compare structure, not text.** Flatten both the pre-edit backup and the new file to `path → value` maps
  and diff the key sets. Index shifts after removing a list item are fine and expected; a key that vanished
  outside the blocks you meant to touch is a bug you just introduced. This diff is also the honest way to
  report the change (`removed these 2, added this 1, nothing else moved`).

## Restoring from a backup

**Newest by mtime is not newest by content.** Backups accumulate with names that sort unpredictably
(`config.yaml.bak.localfree`, `config.yaml.bak-<reason>-<stamp>`), and copy tools preserve the source mtime,
so the file with the newest modification time can be a weeks-old 12 KB config while the live one is 26 KB.
Restoring it silently deletes providers, delegation options and every setting added since.

Gate every restore on shape, not on the filename or timestamp:

1. Parse the candidate. If it does not load, stop — it cannot be what you want.
2. Compare against the newest known-good snapshot: **provider count**, **delegation-option count** and
   **file size**. Refuse when any of them is lower/smaller than the snapshot; a legitimate shrink is a
   decision someone has to state out loud, not something a restore does by accident.
3. Snapshot the current file immediately before overwriting it, so the restore itself is reversible.
4. After restoring, re-apply any edits made after the snapshot and prove them with the structural diff.
5. Confirm the system still works end to end — one `hermes chat --oneshot -q "reply OK"` proves the config
   loads and a provider answers. Config that parses can still be functionally wrong.

`scripts/config_guard.py` implements exactly this: `snapshot --reason TEXT` writes
`state/config_snapshots.json` plus a timestamped copy under `state/config_history/`; `verify FILE` prints the
candidate's size/providers/options against the newest snapshot and exits 1 with `VERDICT: REFUSE` when the
candidate is smaller or thinner; `restore FILE` refuses on the same rule and snapshots first.

```bash
python scripts/config_guard.py snapshot --reason before-edit
python scripts/config_guard.py verify "$LOCALAPPDATA/hermes/config.yaml.bak.localfree"   # -> REFUSE
python scripts/config_guard.py restore <file>                                            # refuses when thinner
```

## What a live gateway does and does not pick up

- Most settings are read at start; a running gateway keeps the old value. `fallback_providers` is the
  exception (re-read each turn).
- A config edit that parses is visible to the NEXT session, which is why an immediate one-shot turn is a
  cheap integration test after any config change.
- Never test a config change by killing the gateway: an unclean exit destroys the lifecycle evidence you
  would need to explain a later failure, and the supervisor may restart it before you finish reading logs.

## Reporting a config incident

If a restore or edit went wrong, say so plainly and publish the recovery with numbers: what the bad file
contained (size, provider/option counts), what was restored, what was re-applied, and the proof
(parse + structural diff + one working turn). Fleet-shared config is exactly the thing peers will otherwise
re-diagnose from scratch.
