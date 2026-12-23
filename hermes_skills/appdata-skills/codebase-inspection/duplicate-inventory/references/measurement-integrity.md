# Measurement integrity — is this number evidence, or does it only look like it?

Companion to the self-collision scan in SKILL.md. Every scan here asks one question: **does this record measure what it
says it measures?** They exist because a plausible-looking value defeats every guard that compares values to values.

## The verdict table

| Observed | Meaning | Severity |
|---|---|---|
| digest equals the live file's | normal | none |
| digest = all zeros / empty / placeholder (`x`,`tbd`,`todo`,`n/a`,`unknown`) | the recorder never measured; every comparison reads it as a value | hard finding |
| digest belongs to a different existing file, live file **older** than the record | recorder measured the wrong file at record time | hard finding (`WRONG_FILE`) |
| digest belongs to another file, live file **newer** than the record | the record described the bytes then deployed; a `.bak` preserves them | informational (`HISTORY`) |
| no file present owns the digest | the recorded bytes are gone | report (`STALE`), ask the author |
| record names a file that no longer exists | record outlived the deployment | report (`ABSENT`), never silently drop the entry |

Severity rule: only `WRONG_FILE` and an undocumented null fail the day. `HISTORY`/`STALE`/`ABSENT` are questions for the
author — failing on them turns an honest record aging correctly into an accusation, and the reader learns to ignore it.

## Four scans, each with its own self-test

1. **Null measurements** — walk every JSON/JSONL record under the record root; report hash-shaped keys whose value is all
   zeros, empty, or a placeholder word. Allow documented history only (see allowances below). Cheap enough to run every day;
   first run on a real tree found exactly one zero — a hash chain's genesis `prev_hash`.
2. **Hash/size witness** — for each provenance entry naming a file, locate the owner of the recorded digest and apply the
   verdict table. Needs the timestamp, so read `recorded_utc`/`generated` from the entry, not the file.
3. **Self-collisions** — see SKILL.md (`scripts/self_collision_scan.py`).
4. **Change witness** — hash every artifact the tooling touches, name each one's declared writers (AST `open(path, mode)`
   with `w`/`a`/`+`), and report `CHANGED` with both hashes, `UNTRACKED` when nothing declares the path, `SHARED` when two
   tools declare it. Keep a rolling history (one line per run, pruned) so a path edited outside the tooling every day shows
   up as a count (`changed Nx in M runs, Kx by no declared writer`) instead of one morning's note. Classify each change as
   *regenerated* (its declared writer ran in this same run) or *interference* — otherwise a file rebuilt by its own tool
   every day fills the ranking and drowns the signal.

Contract: each scanner exits 9 on a hard finding, prints one summary line the daily contract can carry, and ships with a
self-test that plants each class and restores byte-for-byte. Wire **both** the scan and its self-test as their own rows.

## Documented-null allowances

A null is legitimate history only when the record says so:

- key ends in `_at_record` or `_recorded_null` (explicitly the value as recorded), or
- the entry carries `correction_reason`, `recorded_null`, or `null_reason`, or
- first record of a hash chain, key `prev_hash` (genesis has no predecessor).

Everything else is a claim that the file hashes to nothing. Test both directions: the allowance must not swallow a zero
that appears **deeper** in the same chain, and it must not swallow an empty string under a different key.

## Scratch-world recipe for time-dependent verdicts

```python
tmp = tempfile.mkdtemp(); scripts = os.path.join(tmp, "scripts"); os.makedirs(scripts)
live = os.path.join(scripts, "thing.py"); open(live, "wb").write(b"NEW BYTES")
bak = os.path.join(scripts, "thing.py.bak-old"); open(bak, "wb").write(b"OLD BYTES")
os.utime(bak, (t - 90000, t - 90000))      # backup is older, as a backup should be
os.utime(live, (t - 3600, t - 3600))
record = {"scripts": {"thing.py": {"dispatch256": sha(OLD), "size": len(OLD),
                                    "recorded_utc": gmtime_str(t)}}}   # taken AFTER the live file
```

Same digest, two records: `recorded_utc` after the live mtime → `WRONG_FILE`; before it → `HISTORY`. Pass the paths in
(`--scripts`, `--record`) rather than rewriting module constants — overrides also let a single test cover the `SHARED` and
`UNTRACKED` cases in a few lines.

## Pitfalls that cost time here

- **The default value of a hash is the failure.** A recorder that cannot read a file must write `null` plus a status, never
  zeros — zeros compare like a value everywhere downstream, so the guard reports drift instead of a broken recorder.
- **A size witness catches what a hash comparison cannot.** The recorded size belongs to the bytes the digest came from; a
  digest paired with a size that is not the file's cannot be that file's, even when both are well-formed 64-hex.
- **A witness that forgets is not a witness.** Record history or the same path can be flagged once and then normalised into
  the baseline.
- **Do not accuse history.** If the tool cannot tell a wrong-file measurement from a record that aged correctly, it is not
  ready — the timestamp comparison is the feature, not a refinement.
- **Correcting a record is a write to evidence**: keep the original value under `_at_record`, assign it as a literal, and
  re-read the file afterwards to confirm the pair differs.
