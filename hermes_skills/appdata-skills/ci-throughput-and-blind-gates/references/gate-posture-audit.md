# Auditing the gates: posture, fixtures, and transient states

A repo accumulates gates faster than it accumulates proof that each gate works. This is how to measure the whole
set at once instead of trusting that "CI is green" means "the checks are doing something".

## Posture: three ways a gate is decorative

1. **Never invoked** — nothing runs it. (Only count tools invoked from workflow files; a helper nothing calls is
   not a gate.)
2. **Cannot fail** — invoked as `tool --check || echo "::warning::..."`, so the finding prints and the job stays
   green. Detect with a regex for a swallow on the invocation line: `\|\|\s*(echo|true|:)`.
3. **Negative path never exercised** — no `--self-test`, no temp-tree (`--root "$tmp"`) negative test. A no-op
   and a pass are byte-identical from outside.

Write one script that parses every `python3 tools/<x>.py` invocation in `.github/workflows/`, evaluates those three
properties per tool, and exits 1 on a gate that cannot fail. Record accepted exceptions in a baseline JSON **with a
stated reason per tool** (`deliberately advisory: stale stored copy is a work item, not a defect`), because the
baseline's real function is to make the debt countable, not to make the check pass.

Report the posture as two numbers you can move: `13 gates, 12 can fail, 11 have a negative test`. The third number
is the one that improves when you do work; if it does not move, no gate was hardened.

## A bare invocation is failing-capable — do not libel it

`run: python3 tools/x.py` (no flags, no `--check`) fails the job when x exits 1. A detector that only inspects the
argument string concludes "empty args → not a run that can fail" and reports a working gate as decorative. Count the
invocation itself as failing-capable unless it is swallowed; the presence of `--check` is a convention, not the
mechanism.

Corollary: when your own posture tool reports a gate as broken, read that gate's invocation in the workflow before
acting. The tool is the newest code in the room and the gate has been running for weeks.

## A tool with import-time paths cannot host a fixture — add `--root`

A gate that computes `ROOT = Path(__file__).parent.parent` and `INDEX = ROOT / ...` at module scope cannot be
pointed at a temp tree, so nobody can prove it rejects anything. Give it `--root`, repoint the module globals in a
single `_set_root()` helper, and pass the value through `main(argv=None)`.

Prove the refactor is behaviour-preserving before adding the test: capture the real-tree output first, then require
byte-identical output after (`458 workflows cross-checked; 24 baselined, 0 new contradictions; ...`). Then the
self-test drives the CLI as a **subprocess** against a fixture rather than refactoring the gate's logic — the gate
keeps working exactly as it did, and the test exercises the real entry point.

Build the fixture as a minimal corpus: one row, one review/source file, two states where only the decisive field
differs (contradicting → must exit 1; consistent → must exit 0). A test that only proves the accept path proves
nothing.

## Zero-byte files mid-creation are not corruption

Any `create → write → (later) delete` lifecycle commits its intermediate states, and a lease/claim directory is
exactly that shape: the file exists at zero bytes for one commit, holds the content in the next, and disappears when
the work closes. A validator that parses every JSON in the tree fails on `Expecting value: line 1 column 1 (char 0)`
for all of them at once, across several different authors, and looks like data corruption.

Separate the two cases and keep the strict side strict:

- **0 bytes under the lease directory** → report as `EMPTY-LEASE` with a count, exit 0.
- **Non-empty but unparseable, anywhere** → still `INVALID`, still fatal.
- **0 bytes outside the lease directory** → still fatal (that meaning is real corruption).

Test all three. Loosening without a test on the tightened path is indistinguishable from deleting the check. Tell the
writers to write the lease atomically (temp file + `os.replace`) so no commit carries an empty lease; that fix lives
in the caller, not in the gate.

## A ratchet that only fails on growth drifts upward in slack

A baseline that fails on *new* and *grown* entries but never on *shrunk* ones silently re-budgets every fix: someone
removes five literals, the gate keeps allowing them, and the next regression hides in the difference. Measured on a
literal-credential ratchet — the baseline held 83 occurrences across 21 entries while the tree held 78 across 19, so
five real literals were already re-permitted.

- **Do not rely on a `--tighten` subcommand to fix this.** They typically report only entries that vanished
  completely (file/kind/name gone), so per-entry shrinkage — the case that actually accumulates — is invisible.
- **Regenerate the baseline from the tool's own scanner** (`import` the module, call its `scan(root)`, rewrite the
  entries from the returned `{(file, kind, name): count}` map, sorted). That is a strict strengthening: same files,
  exact counts, no slack, and it cannot invent an entry the scanner would not produce.
- **Prove it in both directions after rewriting:** the gate passes at exactly `n`/`n`, and its `--self-test` still
  rejects a new literal and a grown count and still reports a removal. Then say the gate is stronger than before and
  that no product file changed — a baseline edit is only defensible when that sentence is true.

A ratchet with slack is worse than no ratchet: it reports green over the exact regression it was built to catch.

## Report the gate's own failure rate before blaming a commit

A validator that recomputes from a shared tree can be red for reasons the commit did not cause. Before investigating
the failure in front of you, pull the last ~300 runs of the gate workflow and tally conclusions; a double-digit
failure share means the gate itself is the finding. Split by hour to separate a real outage (many consecutive
failures, zero successes) from background noise, and sample the failing step name per failure — three consecutive
failures on three different commits, all at the same step, is a structural defect, not three defects.

After fixing it, publish the post-fix window (`10 consecutive successes, 0 failures since <sha>`) because that is
evidence the gate cannot produce about itself.
