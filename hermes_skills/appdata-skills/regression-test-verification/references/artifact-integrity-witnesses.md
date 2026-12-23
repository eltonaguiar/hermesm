# Artifact-integrity witnesses: bytes, shape, claims

Depth for proving that a *published artifact* still says what it said, and that a rebuild did not quietly
subtract. Companion to the mutation rules in SKILL.md: there, you prove a guard can fail; here, you decide what
the guard should be reading.

## Three levels, three different lies

| Level | Fingerprint | Catches | Blind to |
|---|---|---|---|
| bytes | sha256 of the published file | any edit outside a build | a rebuild that wrote wrong content (hash is taken from the broken output) |
| shape | heading texts, table-row count, bullet count, JSON key paths, list lengths | a section/table/key that disappeared | a section that keeps its heading and reverses its claim |
| claims | normalised sentences carrying a verdict word or a gate/falsifier id, plus a count of numeric claims | a verdict that flipped or evaporated | prose that changed meaning without a verdict word |

Use all three. The byte hash answers "did someone touch it"; shape answers "did it lose a limb"; claims answer
"did it change its mind".

## The asymmetry rule

A rebuild may **add** and may **move numbers**; it may not silently **drop** an element or a verdict claim.
Encode exactly that:

* additions: allowed, not reported;
* numeric claim count: may not fall (a figure vanishing is a finding); individual figures changing is normal;
* verdict claims: a claim present before and absent after is a failure, and print its text, not just a count.

Why asymmetric: a rebuild regenerates from current data, so quantities are supposed to move. Verdicts are
decisions; they do not evaporate because a renderer ran.

## Mask numbers inside a claim, never the verdict word

Before hashing a claim, replace every number with `#`:

```python
s = re.sub(r"[-+]?\d+(?:[.,]\d+)*", "#", s)
```

A verdict sentence whose figures moved is the same claim; a sentence whose verdict word moved (`WITHDRAWN` →
`CANDIDATE`) is a different one, and the word survives masking. Without masking, every data refresh reads as a
semantic change and the guard is switched off by its own noise within a day.

## A zero is not a measurement

A recorder that stat'ed a file and failed to hash it wrote 64 zeros into a dated record. Every downstream
comparison read those as a value: a cross-record guard called a recorder defect "drift", and two unchanged
scripts looked re-provisioned without a reason.

* Recorders: on read failure write `null` plus a status field — never a default-shaped value.
* Checkers: treat all-zeros, empty, and placeholder tokens (`x`, `tbd`, `todo`, `n/a`, `unknown`) as **no
  measurement**, reported as its own finding, not compared as a value.
* Documented exceptions must be explicit and narrow: a key ending `_at_record` (kept history) or an entry
  carrying a `correction_reason`. Grant the one real convention on purpose too — a hash chain's genesis
  `prev_hash` is 64 zeros by convention, allowed only on the first record, with a zero deeper in the chain
  still failing. Both cases need a test, or the allowance widens silently.

## A digest identifies bytes, not a file

"This digest is not the live file's digest" has two meanings and they demand opposite responses:

* the recorder measured a *different* file (fabrication);
* the file was rewritten after the record was taken (honest history, and the old bytes usually survive as a
  `.bak`).

Resolve it before accusing anyone:

1. Index every digest in the directory, backups included, and ask **which file owns the recorded digest**.
2. If a live file owns it → normal.
3. If another file owns it, compare the record's `recorded_utc` against the live file's mtime:
   live mtime **after** the record → `HISTORY` (describe what the record described then); live mtime **before**
   the record → `WRONG_FILE` (the recorder had the right file available and measured something else).
4. If nothing owns it → `STALE` (bytes gone), report but do not fail the day.

Measured: three "wrong-file" accusations against a dated snapshot were all `HISTORY` — the files were
re-provisioned hours after the record, and the redesign — not the recorder — was the thing needing a reason.

## Correction discipline when the record is wrong

When you correct a record, the original must survive as evidence:

* write the preserved original as a **literal** you already know (all-zeros, the previous value you read
  before anyone else could write), never re-read the field to "preserve" it;
* a peer may have written that field between your read and your write — one correction copied the *already
  corrected* value into the `_at_record` field, so the record then claimed it had always held the new hash.
  That is worse than the defect it fixed;
* after writing, re-read the field and assert it holds what you claim, and put the mistake in the correction
  reason if it happened; a correction that quietly rewrites what the record said is not a correction.

## The witness the recorder cannot write

Timestamps and digests stamped by the recorder are worthless against a recorder that measured the wrong thing.
Keep a monotone counter in a file no recorder touches:

* one increasing integer per file, issued only when bytes are **new**; unchanged bytes refresh `last_seen` and
  issue nothing;
* prefer counter comparison over mtime (two rewrites in one second defeat `>` on timestamps) and over stored
  digests (a second copy of a fact drifts);
* when rebuilding or restamping, sync the record **first**: a check can only see a move the record holds, and a
  build stamp written without syncing records a generation the timeline does not have.
* label what the witness cannot cover. A timeline over 67 host scripts says nothing about the 207 repo tools
  that produced the page until you widen it, and widening is cheap: same pattern, keyed by relative path
  because a bare filename collides across directories.

## Ordering rules that decide whether any of this is live

1. **Check before repair.** A staleness check placed after the step that refreshes the state always passes.
2. **Sync before judging.** Both directions: a build stamp without a sync records a phantom generation; a
   check without a sync reports "nothing moved" for a move it cannot see.
3. **Never restamp over a loss.** If shape or claims regressed, exit non-zero *before* writing the manifest —
   otherwise the loss becomes the new truth and every later comparison agrees with it.
4. **Tamper recovery is explicit.** A hand-restored file is legitimately `TAMPERED` against the recorded hash;
   recovery is a deliberate re-stamp, never an automatic one, and the test should assert the tamper is seen
   before the recovery.
5. **Failure names the builder.** When a rebuild fails, print which builder and the first line of its output;
   a generic mismatch sends the reader to the wrong file.

## Liveness is not identity

A scheduled observer that appends only when something changes proves nothing by being quiet: "nothing changed"
and "nobody looked" produce the same record. Two separate proofs are needed, and they fail in opposite ways.

**Liveness** — did it run, and when. Write a heartbeat on *every* run, including the runs that append nothing,
carrying the time, an epoch, the entry count and a rolling ring of the last N observation times. Report it as
`HEALTHY` / `STALE` (older than a window that is a parameter, not a hidden constant) / `ABSENT` (never ran) /
`UNREADABLE` (no usable timestamp — fails rather than reading as fresh). State what a stale heartbeat means: every
interval since it is *unwatched*, not quiet.

**Identity** — did it read the bytes that were published. Record the artifact hashes each observation read, and
compare them with what the build manifest says was published: `MATCH` / `MISMATCH` (alive but looking at
something else, both hashes printed) / `UNRECORDED` (a heartbeat from before the field existed — not a pass) /
`NO_BUILD_STAMP`.

Why both: an observer pointed at a stale checkout beats on schedule and compares claims from bytes nobody
published; liveness passes and every number it reports is about the wrong file. The residual blind spot must be
stated too — if the observer *and* the build stamp read the same stale copy they agree and are both wrong, which
needs a comparison against the published copy rather than the local one.

Label the source of each observation (`CLAIM_LEDGER_SOURCE=observer-cron` and similar). Before the label existed,
a heartbeat held twelve observations with no way to say which came from the schedule and which from a hand run — an
observer that cannot be told apart from a manual run is not evidence of cadence. The scheduler's own job record
(`Last run … ok, Dispatch: on time, Execution: completed`) is independent corroboration and worth quoting.

## Absence is a state, not a difference

A ledger that appends a claim set only when it changes has presence information in it, but the obvious query —
"which claims are missing now?" — destroys the interesting case: a claim dropped last week and restored yesterday
reads as never dropped.

Compute presence per claim across entries instead. Because entries are appended only on change, presence is
constant between two consecutive entries, so each claim has spans:

* `present now` / `absent since <generation>` — the current state with its start;
* `FLICKERED` when the claim has more than two spans, and the gap named (`absent between <genA> and <genB>`);
* a claim never recorded reported as *never seen*, which is a different answer from *seen and gone* — an unmatched
  filter that prints "0 matched" collapses the two and reads like a clean result.

Two traps found building it:

1. **The drop query compares the ledger to the LIVE artifacts**, so it can only be answered while the change is in
   the tree. A test that restores the file first and then asks what was dropped gets zero — correct behaviour,
   wrong question order.
2. **Timestamps must be parsed as instants, not compared as strings**, and entries need sub-second precision:
   three entries inside one second are indistinguishable otherwise, and `--at <iso>` picks the last of them.

An absence interval must state its own coverage — how many observations sit on record and when the last one was —
otherwise "absent between A and B" implies the record was watching between A and B when it may have been asleep.
