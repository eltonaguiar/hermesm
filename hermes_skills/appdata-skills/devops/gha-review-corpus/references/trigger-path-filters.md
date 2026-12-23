# Trigger `paths:` filters — a filter that matches nothing is a trigger that never fires

A `paths:` entry naming a file that cannot appear in a diff is the config-shaped version of a gate that cannot fail: the
workflow keeps its badge, names its purpose, and never runs in the situation it exists for.

## The check

For every workflow, extract the positive entries from every `paths:` and `paths-ignore:` list under **every** trigger in
`on:` (push, pull_request, and their siblings), then ask whether any file in the target ref matches.

Three implementation details decide whether the answer means anything. Getting any of them wrong produces false findings,
not fewer findings.

| trap | wrong result | right way |
|---|---|---|
| `fnmatch` has no `**` semantics | `a/**/*.py` requires a literal `**` segment and matches nothing → 11 false findings in one pass | compile the glob: `**/` → `(?:.*/)?`, `**` → `.*`, `*` → `[^/]*`, `?` → `[^/]` |
| a negation is not a path | `!docs/**` is an exclude; counted literally it "matches no file" | skip entries starting with `!` and report how many you skipped |
| a working tree is not the branch | a stale clone reports files that exist as missing (4 of 6 findings in one pass were clone lag) | `git fetch origin <branch> --depth=1` then `git ls-tree -r --name-only FETCH_HEAD`, or the contents API per path |

Count and print the denominator (`N positive globs checked, M negations skipped, K files in the ref`). "0 dead filters"
from a loop that read an empty list is the vacuous pass this class of check exists to prevent — return UNKNOWN, not OK.

## The four causes, and which one is the defect

1. **The artifact is gitignored.** A generated file cannot appear in a push diff, so the filter can never fire. Confirm both
   halves: the `.gitignore` line number and a `GET /contents/<path>?ref=<branch>` returning 404. The usual fix is not the
   filter but the trigger (`workflow_run`, `schedule`, or un-ignoring the artifact), which makes it an owner decision.
2. **The path moved or was renamed.** 404 at the ref, with a sibling whose name differs by case or suffix
   (`x.yml` vs `x.yml.retired`, `conftest.py` vs `tests/conftest.py`). Check case-insensitively before claiming absence, and
   remember the glob is case-sensitive — a workflow named lowercase can legitimately self-reference an uppercase file.
3. **The glob points one level away from the real files.** A filter for `tools/<thing>_registry*.py` when the tooling lives
   in `tools/<thing>/h0*.py` matches nothing, so the guard silently fails to run on the edits it exists to police. This is
   the highest-value find of the class: the workflow is live, active, and dead on arrival.
4. **The self-reference is missing on one leg.** A `push` leg that names its own workflow file and a `pull_request` leg that
   does not means the PR path never re-tests a change to the workflow itself. Add it to both.

## What a guard scoped off means

A guard designed to protect an append-only artifact is only as good as its trigger. When the glob misses the directory
holding the tooling, edits to that tooling never run the guard — the exact situation it was written for — while every run
that does happen is green. Report it as "the guard's trigger cannot fire for its own subject", with the glob, the actual
directory and the file count, and say which of the two you shipped: a **retarget** (the filter now matches) rather than a
**defensive** change (the workflow tolerates the bad input).

## Ship it as a gate, not as a scan

- Require an explicit repo root **and** an explicit tree ref; refuse to read a working tree. The clone is the single largest
  source of false positives in this check.
- Exit 2 (UNKNOWN) on an empty file list or an empty workflow set, so absence can never read as health.
- **Fail on any finding that is not allowlisted, regardless of count.** A numeric ceiling beside an allowlist lets four
  unlisted dead filters pass because the budget is four; the allowlist is residue *with a written fix*, not a budget.
- Give every allowlisted row its reason and the fix it is waiting on ("gitignored at .gitignore:222, needs an un-ignore or a
  different trigger"), so the row is open work rather than a passing state.
- Self-test with negative cases: a glob that matches is not flagged; a glob that matches nothing is flagged; a negation is
  skipped; `**/` matches zero directories and one; an empty file list flags positives and not negations; an allowlisted row
  is suppressed. Then prove the gate can go red by emptying the allowlist once.

Related: `logs-and-run-dating.md` ("The workflow file's own header is prior art" — many of these filters already carry a
`# CORRECTION` block saying they cannot fire).
