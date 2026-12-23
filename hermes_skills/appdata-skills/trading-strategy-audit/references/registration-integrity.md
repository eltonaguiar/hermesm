# Registration integrity: anchor, lock, threshold

A pre-registered trading claim lives in three records that must agree, and each disagreement has its own exit code. When
one of them is red the temptation is to re-record the hash that broke — that is the move this file exists to slow down.

## The records and what each one pins

| Record | Pins | Typical file |
|---|---|---|
| registration | the rule text and the falsifier | `prereg_<claim>.json` |
| lock | sha256 of the canonicalised `{rule, falsifier}` block | `prereg_<claim>.lock.json` |
| anchor | the same rule hash **plus** a sha256 per implementation file | `prereg_<claim>.anchor.json` |
| registration `monitor.checksums` | the same implementation hashes a second time, enforced by the wrapper | inside the prereg |

The lock proves the rule was not edited after registration. The anchor proves the code that produces the numbers is the
code that was registered. Neither proves the registration was right.

## Exit-code map (read the code before the message)

| Code | Meaning | What to do |
|---|---|---|
| 0 | records agree | nothing |
| 2 | monitor changed since registration (wrapper's checksum copy) | see duplicate-hash rule below |
| 3 | rule edited, lock not re-recorded | real drift: diff the rule, do not re-lock casually |
| 4 | anchor mismatch (rule hash or code hash) | triage: which side moved, and can the old bytes be recovered? |
| 5 | code threshold differs from the registered threshold | the code and the registration disagree about when to withdraw |
| 7 | forward record stopped advancing | the producer died, not the strategy |

## Triage order

1. **Run the live invocation first, not the suite.** A guard suite that exercises the anchor on a sandbox copy can pass
   6/6 while the real files fail; that is the normal way anchor drift stays invisible. Run the checker against the tree
   it protects (`monitor --verify-anchor`-style) and believe that result.
2. **Which side moved.** Compare the recorded hash to the live file hash per file; a code hash means the implementation
   changed, a rule hash means the registration changed. They have different owners and different remedies.
3. **Can the old bytes be recovered?** If the file is tracked, `git log`/`git show <rev>:<path>` and diff — that is the
   cheap, honest path and should be tried before anything else. If it is untracked (common here), the previous bytes are
   gone and no diff exists; say so explicitly rather than implying you reviewed the change.

## Renewing an anchor honestly

Re-anchoring is legitimate, but it must cost a reason and evidence, or it is just a rubber stamp with a timestamp.

- Require a written reason of real length (>=40 chars) that says *what changed and why the claim still holds*.
- Require **measured figures the checker reproduces right now** and refuse on any mismatch, printing expected vs measured
  per field. Figures are the only evidence that survives when the bytes are gone: drawdown, benchmark drawdown, CAGR,
  falsifier status — whatever the claim asserts.
- State the weakened guarantee in the anchor itself. Byte identity with registration is not recoverable once the file has
  changed; what you can assert is *this file prints the registered numbers as of <time>*. Write that sentence into the
  record so the next reader inherits the truth, not the reassurance.
- **Move every copy of the hash in the same act.** The anchor's `code_sha256` and the registration's `monitor.checksums`
  are two records of one fact, enforced by two different code paths. Re-anchoring one leaves the tree red with
  `monitor changed since registration` and looks like a fresh defect. Update both or neither, and record why.
- Never re-anchor a drift you have not explained. If the numbers moved as well as the bytes, the claim is in question and
  the anchor is not the problem.

## Two copies of a hash is a design defect, not a workflow

The duplicate-hash rule above is a workaround. The durable fix is one owner: either the anchor's code hashes are generated
from the registration's list, or a build step refuses when the two disagree. Add a check row that compares them before
anything reads either, so a half-finished re-anchor is impossible rather than merely uncomfortable.

## Registering and falsifying a new measurement

When the audit turns to a new test rather than an existing record:

- **File the thresholds before the measuring tool exists.** The registration is written first, with the split rule, the
  statistic, the cost floor and the minimum n; the tool is written after. A registration written after the numbers is a
  description, not a test.
- **Fix the split and do not re-split.** A chronological split at the median entry date is defensible; trying a second
  split after seeing the result is not. If a second split is informative, report it as disclosed sensitivity, never as the
  verdict.
- **Report definition sensitivity.** Two defensible non-overlap rules (entry-order greedy vs earliest-finish) moved one
  candidate's holdout t by about 0.8 with identical n. State which definition is registered and show the other's number
  beside it, so a reader can see whether the verdict depends on the choice.
- **Pre-register the robustness falsifier, not just the headline one.** Removing the single largest contributing symbol
  is the test that separates a rule from one name's run: a candidate can pass its main statistic and fail this, and it
  must be recorded as a *candidate with a triggered falsifier*, never as an edge.
- **A triggered falsifier blocks promotion in code.** While any registered falsifier is in a triggered state, the gate
  must stay BLOCKED with zero capital and zero proven claims, and the record must also say how the falsifier could be
  cleared (sample, statistic, threshold, windows, minimum n, and what failure means) — otherwise the candidate is either
  blocked forever or argued past by whoever is in a hurry.
