# Auditing a deploy fan-in: many workflows publishing to one site

Use when a repo has dozens of workflows that upload to the same host, and the question is whether they
can overwrite each other. The surface looks alarming and is usually inert — this file is the sequence
that decides it, in the order that kills the false positives cheapest first.

## The four readings that make a collision real

A collision needs **same host**, **same path**, **same filename**, and **concurrent execution**. Each
of the four is a separate check, and the first three are where most claims die:

### 1. `rm -rf` in a cleanup step is not `--delete`

A `--delete`/mirror-delete removes files it did not write. A cleanup line removes a **dedicated temp
directory the same job created**. Grepping for `--delete|rm -rf` and reporting the hits as mirror
deletes produced a wrong finding in one pass: the only matches were `rm -rf $SYNC_SCRIPT_DIR` and
`rm -rf _sync_dumps`, i.e. tidy-up after upload. Read the target of the delete, not the flag.

### 2. Path equality is not target equality — FTP chroots

`cd /findtorontoevents.ca` (or any docroot path) typically exists on **every** host the repo deploys
to, because each FTP server is chrooted to its own site root. Two workflows therefore "publish the same
path" while hitting different servers. Resolve the host per workflow from the credentials it names
(`secrets.FTP_SERVER` vs `secrets.FTPGODADDYHOST_*`) and compare only same-host pairs. One pair looked
like a triple collision on eight files until the third member turned out to target the mirror host.

### 3. Check the trigger: a generator→publisher chain is not a race

Before declaring two workflows redundant, read `on:`. Measured shape: workflow A (`workflow_dispatch`)
runs a backtester and commits `STOCKS/competition/*.json`; workflow B is `push` on
`STOCKS/competition/**` and FTP-deploys the result. They write the same files to the same host and are
the **designed pipeline**, not a conflict. A deploy that fires on the data path its sibling commits is
*correct* duplication-free architecture, and disabling either one breaks the chain.

### 4. A per-workflow lock key serialises only against itself

`concurrency: group: ${{ github.workflow }}-${{ github.ref }}` looks like a deploy lock and is not: it
serialises runs of *one* workflow, never two different ones. That is a real gap in intent — but report
it as intent, then check 1–3 before claiming a live hazard.

## Score the mitigation before escalating

- **Readback verification converts a lost race into a detected one.** A publisher that compares the
  sha256 of the served file against the local one and exits non-zero on mismatch cannot silently lose
  an upload. When the only overlapping pair is one such workflow plus two `workflow_dispatch`-only
  ones at 0 runs, the residual risk is negligible and the honest answer is "no action".
- **Scoped uploads beat whole-tree mirrors.** `mput *.json` into a subdirectory touches nothing else;
  a `mirror -R --delete` of the docroot touches everything. Rank publishers by blast radius, not by
  count.

## If a shared lock is genuinely warranted

The mechanism is already specified by the repo's own guards, so use it rather than inventing one:

- a **literal** (non-expression) group shared by N workflows requires `queue: max` in **every** member,
  otherwise one member replaces another's pending run;
- `queue` must never be combined with `cancel-in-progress: true` (GitHub rejects the file, and the
  workflow then never runs at all);
- expression groups are deliberately out of static scope, so a lint over them proves nothing either way.

Check both the contract test and the lint script before editing — one repo carried
the rule in a test *and* an identical check in `scripts/*_lint.py`, so a new group fails CI twice.

## A deliberately disabled cron is not a missing schedule

When a generator's schedule is commented out, read the header before reviving it. Measured: a
competition backtester's cron was off because the script it exists for was **not on main** — lost in a
history strip — and the old `if [ -f ... ]` guard had turned every scheduled run into a green no-op
that still held a runner slot while three steps published nothing. A hard preflight plus a commented
cron was the fix. Uncommenting the schedule without restoring the script re-creates the silent no-op;
the header states the precondition.

## The rule that outlives the checklist

**Before claiming a fan-in collision, establish (host, path, filename) equality — and check whether one
workflow's trigger is the other's publish event.** A negative result here is worth publishing: it stops
the next agent from "fixing" a topology that is working, and it names the four readings so the next
survey is minutes rather than a cycle.
