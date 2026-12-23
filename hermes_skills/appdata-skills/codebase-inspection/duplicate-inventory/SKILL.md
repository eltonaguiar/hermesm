---
name: duplicate-inventory
description: Use when scanning a repo for duplicated facts with guards.
version: 1
author: Hermes Agent
license: MIT
metadata:
  hermes:
    tags:
      - duplicate-inventory
      - repo-consistency
      - quality-control
    related_skills: []
---

# Duplicate Inventory — build a tool that finds duplicated facts and guards them

## When to Use

Run this when a repo stores the same fact (code hash, count, verdict, date, top-N list) in two or more files with nothing comparing the copies.

Run it a level down as well: a single file that contains two versions of itself (a name defined twice, a key set twice in
one literal), and one output path opened for write by more than one tool. Same defect — a fact stored twice — with both
copies inside one file or split across writers, and the interpreter raises nothing for either. Cross-file copies drift when
someone edits one side; in-file copies are *already* one being shadowed, invisible until the two disagree in behaviour.

## Procedure

1. Write the scan tool (Python). Point it at the directory holding the facts (typically docs/). It loads every JSON file and extracts two signal types:
   - sha256 hashes (64-hex strings) — same hash in 2+ files = duplicated claim
   - integer counts — same count in 2+ files, bounded to 2–50 files to avoid noise from common small numbers

2. Seed list — start from hand-identified duplicates known from the current incident. Each seed entry records: fact description, locations (relative paths), fields involved, guard path (the script/test that keeps copies in sync) or NONE, first_seen date, reason, source=seed.

3. Pattern discovery — for hashes, report any hash appearing in 2+ different files regardless of file count. For counts, only report when the count appears in 2–50 files (skip counts appearing in 100+ files — those are generic small integers, not meaningful duplicates).

4. Validate guards — before marking a pair GUARDED, confirm the guard path exists as an actual file. Mark NONE otherwise.

5. Exit code — exit 0 if every pair has a guard; exit 9 if any pair is unguarded.

6. Acceptance test — plant a deliberately unique duplicate (e.g., a unique count like 424242 in two test files), run the tool, confirm it detects the plant without being told, then delete the test files.

7. Write the inventory — JSON with schema version, generated_utc timestamp, total_pairs, unguarded_count, rows (all pairs with guard/NONE), and unguarded list.

## Self-collisions: one file that contradicts itself

A separate scan, because the JSON/hash inventory cannot see inside a source file. Parse every source file with `ast` and
report three classes — no execution, so it is cheap enough for every run:

- **duplicate top-level `def`/`class` names** — the later binding wins and the earlier is dead code that reads as live;
- **duplicate constant string keys inside one `dict` literal** — the later value wins, silently;
- **one output path (`docs/…` and the like) opened for write by more than one tool** — last writer wins and which one is not
  recorded anywhere.

Exit 9 with one line per finding naming the file and both line numbers. Wire the scan *and* its self-test into the daily
contract as their own rows so a concurrent edit surfaces the same day it lands. A ready-to-run implementation, root
configurable: `scripts/self_collision_scan.py`.

Pitfalls specific to this scan:

- **Define the writer population by the operation, never by the string.** Walk `ast.Call` nodes for `open(path, mode)` with
  `w`/`a`/`+` in the mode. A first version that flagged every file *mentioning* a path reported nine "writers" for a
  read-mostly ledger — and a detector that cries wolf teaches its reader to skip the row, which is worse than no detector.
  Same rule as the count-threshold pitfall below: the population must be the thing you are actually hunting.
  **`git add` is a commit, not a production.** The same rule in shell syntax: a workflow that stages an artifact it did not
  compute is publishing someone else's output. Counting staging as producing reported "6 workflows write X" for a file with
  exactly one producer — measured, that conflation produced 18 of 19 duplicate-producer findings and buried the one real
  case (two variants of the same auditor writing one temp path). Split the two hazards, because they need different
  remedies: **writers** (`> path`, `>> path`, `open(...,'w')`) are two sources of truth that can diverge; **committers**
  (`git add path`) are a push race where the last writer to the branch wins. Report writers at blocking severity, keep
  committers advisory, and mention the staged-by set only inside a genuine multi-writer finding as context.
- **Plant each class in a scratch copy of the tree, not in the live one.** Rewrite the scanner's root constant to point at a
  temp tree, append the defect there, and assert the finding; the case that proves the detector works must not be able to
  corrupt what it audits. One case = one defect class = one assertion on the emitted finding kind.
- **Reconcile a concurrent edit to ONE implementation, and say which survives.** Two agents editing one builder produce
  duplicate definitions and duplicate emission keys with no error — duplicate dict keys are legal Python and the last wins.
  Keep the implementation whose input is generated and freshness-checked, delete the other together with its emission key,
  and record the reconciliation in the artifact; a reader of the diff cannot tell which copy was live.

## A digest must answer "of which bytes?"

A hash that differs from the live file's is not automatically drift. A recorder can hash the wrong file, and the record then
looks perfectly measured. Triage in this order, and never report the first step as the verdict:

1. **Find who owns the digest.** Index every digest in the folder the record describes, backups included, and look up the
   recorded digest. If a different existing file hashes to it, the record names one file and measured another.
2. **Let a clock decide what that means.** If the live file's mtime is *later* than the record's `recorded_utc`, the record
   described bytes that were deployed then and a `.bak` preserves them → `HISTORY`, informational. If the live file was
   already in place when the record was taken, the recorder measured something that was not the deployed file →
   `WRONG_FILE`, a hard finding. If no file owns the digest → `STALE` (the bytes are gone; a question for the author, not
   proof of fabrication).
3. **Say why the distinction is the whole point.** "The digest is not the live file's" has two opposite meanings — a
   fabricated measurement and an honest record of a file that later changed — and a tool that reports both as findings
   trains its reader to skip the row. Same failure as defining writers by mention instead of by operation.
4. **Prove both classes in a scratch world with controlled times.** A clean tree cannot demonstrate the failure it must
   catch: build a temp scripts dir plus a temp record, `os.utime` the live file and the backup to known offsets, and assert
   the same digest yields `WRONG_FILE` when the live file is older than the record and `HISTORY` when it is newer.
   Give the checker `--scripts`/`--record` overrides so the test never points at the real folder.

Decision table, the documented-null allowances, and the four scans this umbrella now covers:
`references/measurement-integrity.md`.

## Over time: generations, schemas, and what a rebuild must not lose

- **Keep one witness the recorder does not write.** A record's digest and its timestamp come from the same program, so a
  recorder that measures the wrong file also stamps the wrong moment. Maintain a monotone generation per file in a
  separate store and place each record on that timeline (`ON_TIMELINE`, `PREDATES_DEPLOY`, `NOT_ON_TIMELINE`,
  `UNVERIFIABLE`). Unchanged bytes refresh `last_seen` instead of issuing a generation.
- **Key by relative path and name the scope.** A bare filename collides across directories (`host:<name>`,
  `repo_tools:<relpath>`). One digest over every `(scope, path, generation)` triple — the **tree generation** — lets an
  artifact set cite the exact state that produced it.
- **A repeated byte sequence is not a new deployment.** Re-appending identical bytes reproduces a state already on the
  timeline: no generation is issued and "did it move?" is honestly *no*. Test mutations must write a unique marker and
  assert the edit landed.
- **Bind artifacts by hash in a manifest, never by editing them.** A stamp written into a generated file is wiped by its
  own renderer and that artifact's staleness guard then goes red — the stamp fights what it describes. A manifest gives
  `TAMPERED` (bytes are not what the build wrote) separately from `STALE` (files moved since); red reserves itself for
  tampering or a builder that failed.
- **A rebuild may add, never silently subtract.** Hash checks cannot see a dropped section, because the rebuild writes
  the record of the broken output too. Fingerprint the shape (headings, table rows, bullets, JSON key paths) before the
  builders run, compare after, and fail naming each element that left.
- **A schema change must not turn readers into no-ops.** Moving a record from `scripts` to `scopes` left a join reading
  only the old key; it reported success while comparing nothing. Teach readers both shapes or refuse an unknown schema.

Timeline design, the tree generation, the build manifest and the shape fingerprint, with the test that proves each:
`references/artifact-provenance-timeline.md`.

## Repairing a record without rewriting its history

- **Write the historical value as a literal you know, never by copying the field you are about to overwrite.**
  `rec["…_at_record"] = rec["…"]` reads whatever is in the field at that instant; another agent can land a write between
  your read and your write, so the "original" you preserve is already the corrected value — a correction that quietly
  rewrites what the record said, which is worse than the defect it fixes. Assign the literal (`"0" * 64`, the digest you
  actually observed from the backup) and then re-read and assert original != corrected.
- **Correct the record, not the guard, when the file is proven unchanged** — canonical hash equal to the live bytes at the
  same size is the proof. Keep the original in a `…_at_record` field, state the reason with a timestamp, and leave the
  guard's rule intact. Reverse the decision only when the canonical record itself is the stale side.
- **A null may stay only when the entry documents it**: a key ending `_at_record`/`_recorded_null`, or a sibling
  `correction_reason`/`recorded_null`/`null_reason`. Scan the whole record tree for undocumented nulls rather than fixing
  the one instance you noticed, and allow a hash chain's genesis `prev_hash` (64 zeros) on the first record **only** — with
  a test that a zero deeper in the chain still fails, so the allowance cannot quietly widen.

## Shell hygiene (always)

- Call Python by absolute path (e.g., C:\Users\zerou\AppData\Local\Programs\Python\Python314\python.exe), never bare python.
- Pop PYTHONPATH and PYTHONHOME from the environment before spawning Python — Hermes venv leaks kill python.exe at load (0xc0000142).
- Use execute_code+Python for file and shell operations, not terminal — the bash wrapper is broken at line 77.

## Pitfalls

- Count discovery with threshold >=10 produces massive noise (common small numbers appear in 100+ files). Use >=50 and bound file count to 2–50.
- Hash discovery finds many same-file repetitions; filter to cross-file duplicates (same hash in different files) to avoid noise.
- Always verify each guard path actually exists on disk before marking a pair as GUARDED — a missing guard file means the pair is unguarded.
- A repaired pair needs a guard that can fail: when the copies have already diverged, fixing one side or deleting the copy is
  the repair, and the guard is a comparison that refuses disagreement and names both records. A guard that only compares the
  field when it has the expected type skips every wrong-typed value — assert the type, do not let it choose the checks.
- **A duplicate you introduce is a decision — guard it, do not dismiss it.** Recording a digest for every file in a new
  store re-created three hashes that an existing self-check already pinned, and the ratchet failed the day: correct, because
  two records now held one measurement. Dismissing the collision as a "value coincidence" would have left the pair
  unguarded. Register a **two-way guard** instead: a claim list naming, per pinned value, the file and key path holding the
  pin plus the path it describes in the other record, then assert the two agree and fail with "one of the two moved alone".
  That turned "3 unguarded hash duplicates" into a guard that fires on a planted divergence and passes on restore.
- **A key path into JSON is a list of keys, not a slash-joined string.** A digest walker shaped `for k in keys` over a
  `"files/tools/x.py/sha256"` string iterates characters and raises `KeyError` — worse, the failure reads as "the pin cannot
  be read", which looks like a defective record rather than a defective path. Pass `["files", "tools/x.py", "sha256"]`,
  because the file key itself contains a slash and cannot be split on one.
- Test files planted for acceptance must be removed after verification; leaving them pollutes the next inventory run.
- **A zero, a null or an empty hash is not a value — it is a recorder that failed.** A dated snapshot recorded a 64-zero
  sha256 for two scripts while also recording their correct byte sizes: it stat'ed the files and failed to hash them, and
  every downstream comparison then read `0000…` as a hash and reported "drift from canonical". Distinguish
  no-measurement from divergent-measurement in the guard itself ("the record carries NO hash — a record with no
  measurement is not evidence about the file", then skip the value comparison), and correct the record rather than the
  guard: prove the file is unchanged (canonical hash equals the live bytes at the same size), write the verified hash,
  keep the original in a `…_at_record` field, and state the reason with a timestamp. Any tool that writes a hash must
  raise or write null on a read failure — never a sentinel that reads as a value to every comparison downstream.
- **Pair the same measurement, and never guess a pair for someone else's artifacts.** A two-way guard compares values, so
  the copies must point at *the same* measurement: pairing a `sha256_crlf_normalised` field against a `sha256_lf` field
  turned a green pair red the moment the normalisation mattered, and the guard then looked like evidence of drift. Read
  both field paths before registering, put the caveat in the guard's `why` when two normalisations genuinely must agree
  ("they agree today, which is the claim"), and when a guard you did not write starts failing, revert your speculative
  pair and hand the finding to the artifact's owner — inventing pairs across another agent's files is how an inventory
  acquires guards nobody understands.
- **When several guards fail at once, suspect a regeneration in flight — reconcile inputs, do not edit guards.** A peer
  rebuilding an upstream file leaves every artifact that declares it as an input holding the old hash: measured, twelve
  guards red in one run because `ledger_reconciliation.json` hashed `9a0e3238…` while `leverage_envelope_gap.json` still
  recorded `29492d04…` for it, and a second pair where two reports recorded different trees for the same gate. Neither
  copy is wrong; they were written at different moments. Report the pairs with both values and card an input-hash
  reconciliation step (recompute each artifact's declared inputs in dependency order, rewrite only those fields, then
  re-run the guards) rather than weakening a guard so the daily goes green while the record disagrees with itself.
- **A reconciler must propagate in memory to a fixed point — writing only at the end misses the next layer.** When an
  artifact is rewritten, its OWN hash changes, and other artifacts that record IT as an input go stale in turn. A pass
  that loads each file fresh from disk and writes all changes after the loop therefore fixes one layer per run: the
  first apply rewrote 14 recordings, a second run found 13 more. Keep the mutated documents in an in-memory dict across
  iterations (re-read from that cache, not from disk), iterate until a round changes nothing, then write once — and prove
  idempotency by running `--check` again and asserting zero stale remain. Accept the rewrite of only the fields the
  guard's `copies` paths name, never the whole file, and leave artifacts whose source file is missing untouched but
  reported (they need an explicit stale annotation, not an invented hash).
- **A guard's accepted vocabulary is part of its contract.** A provence rule matching only `re-provisioned|Corrected
  <date>` reported an honest `Repaired <date>: missing import` entry as undocumented drift; widen the pattern to any
  documented repair and keep the requirement (a reason that says what changed) rather than the exact phrase. When a
  deployed file changes seconds after its canonical entry was written and nothing states why, record the delta you can
  prove (size, mtime, the functions it now carries) and mark it `owner_review_required` — do not invent a rationale, and
  do not re-stamp the hash silently.
