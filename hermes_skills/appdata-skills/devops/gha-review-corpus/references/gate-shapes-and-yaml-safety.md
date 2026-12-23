# Shapes of a gate that cannot fail, and the YAML safety checks that keep a merge loadable

Use with `references/gate-posture-and-self-tests.md` (which covers proving a gate can fail). This file is about
*recognising* the shape in someone else's workflow, and about editing workflow YAML without shipping a file GitHub refuses
to parse.

## Four shapes of a step that cannot fail

Mask-scanning rules ("a gate-shaped step that swallows its own failure") match only the first three. The fourth is invisible
to them, so a scan reaching zero findings is NOT evidence the class is exhausted.

| shape | how it looks | detectable by |
|---|---|---|
| masked exit | `continue-on-error: true` on a verify step | mask-token scan |
| always-succeed fallback | `cmd \|\| true`, `cmd \|\| echo "... (non-fatal)"` | mask-token scan |
| unread outcome gate | failing step sets `id:`, a later step never reads `steps.<id>.outcome` | graph scan |
| **conditional with no failure arm** | `if [ "$s" = 200 ]; then echo ok; else echo ok; fi` | **nothing** - no mask token exists |

For the fourth: a verify-shaped step (name contains verify/check/health/validate/audit, or the body curls a URL and prints
a status) whose failing branch neither `exit`s non-zero nor emits `::error` is a gate that cannot fail. Both arms printing
the same line is the giveaway. Add a counter, emit `::error` per failing item plus a summary `::error`, then `exit 1`.

When a mask scan reports zero, run this check before claiming the class is exhausted, and say plainly in the writeup that a
zero count covers only the shapes the rule can see.

## Before you unmask anything

Measure the live value the assertion claims, then decide:

- If the target is healthy (URL 200, API field present), unmasking changes nothing today and only bites the day it breaks.
  Stamp that measurement in the commit message so the reviewer knows it was checked, not assumed.
- If the producer never emits the asserted field, do NOT assert on it. Derive the value from a field it does emit, and log
  that it was derived (`Data Age: 30 min since last_scan (API emits no data_freshness; derived)`), with thresholds stated in
the code. Asserting on an absent field guarantees a permanent failure that says nothing about the system.

## Verdict vs crash: scripts that exit non-zero to mean "condition found"

A monitor that exits 1 when it detects a problem is reporting a verdict; a traceback also exits 1. Wrapping it in `|| true`
makes both look healthy. Split them on a marker the script prints immediately before exiting:

```bash
rc=0
python scripts/monitor.py > /tmp/monitor.log 2>&1 || rc=$?
cat /tmp/monitor.log
if ! grep -q "OVERALL STATUS" /tmp/monitor.log; then
  echo "::error title=monitor crashed::no verdict line (rc=$rc)"; exit 1
fi
if [ "$rc" != "0" ]; then
  echo "::warning title=unhealthy::monitor reported issues - see the log above"
fi
```

Crash -> red. Unhealthy verdict -> `::warning`, run stays green: the broken upstream is the incident, and a red build on
top of it is noise that hides the next real failure.

## bash -e status capture

Actions runs `run:` blocks under `bash -e`, so `cmd; rc=$?` aborts on failure and the assignment never happens. Use
`cmd || rc=$?`. Initialise counters (`STATUS=000`, `FAILED=0`) and re-default after an assignment
(`[ -z "$STATUS" ] && STATUS=000`) so a hard curl failure reports a value instead of an empty string.

## Editing workflow YAML without breaking the file

1. **A step's keys can appear AFTER `run:`.** `continue-on-error` sitting below the `run:` block is still the step's key.
   To find or remove a step key, scan from `- name:` to the next `- name:` or lower-indent key, never just the header above
   `run:`.
2. **Parse, mutate the string, rewrite the block.** Take `step['run']` from the parsed YAML (it is dedented), edit it, then
   re-indent every line to the block's actual indent before writing. Compute the indent from the file, and preserve
   blank-but-indented lines as spaces - an exact-string replace fails when the only difference is a trailing indent on blank
   lines. For inserting a new step block, splice by line range instead of matching text.
3. **Parsing is not validation.** PyYAML silently accepts duplicate mapping keys (last wins); GitHub rejects the file with
   HTTP 422 `failed to parse workflow: 'env' is already defined`. Validate every edit with a Strict loader that raises on a
   repeated key before pushing. Adding a second `env:` to a step that already had one ships an unparseable workflow while
   every local check passes.
4. **Test embedded shell before pushing.** `bash -n` for syntax; run the block under `bash -e` with PATH-shimmed `curl`
   for each arm (healthy / one item failing / hard failure) and assert the exit code and the annotation emitted.
5. **Test embedded Python** by `compile()`-ing each block; an indentation slip in a heredoc fails the run, not the push.

## A gate's failure message must identify its cause

An exact comparison paired with a hand-written diff over a hardcoded key subset produces unactionable verdicts:
`stale against INDEX (0 difference(s)); run --write`. Compare every key (`set(have) | set(want)`), report the character
position where values diverge, and add a byte-offset fallback for when the exact comparison fails but no key differs. Any
gate whose failure text cannot name a field is a gate that costs a session to debug.

## Concurrency hides the run you dispatched

Dispatching a workflow right after merging it can be cancelled by that merge's own `push` run under `cancel-in-progress`.
A cancelled run with no jobs (`jobs.total_count == 0`) is not a failure and not a validation. The push-triggered run of the
merge commit is the validation - quote its run id.

## Recording where a workflow's output goes

When a row must carry `writes / on_main / non_writer_readers / state`, measure all four rather than inferring:

- `writes`: the path the workflow commits (look for `git add`, output redirects, and the module's write call).
- `on_main`: `git ls-tree -r --name-only origin/main` and check membership.
- `non_writer_readers`: `git grep -l -F <path> origin/main --`, minus the producing workflow file.
- `state`: `partial-api` when the file is delivered correctly but its contents are degraded upstream; `orphaned` when
  nothing reads it; `uncommitted` when it never reaches main. Name the mechanism in a note.

"It ran successfully" says nothing about whether the number reached the page - the delivery link and the content quality
are separate verdicts.
