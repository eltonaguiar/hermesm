# Bulk YAML surgery across a workflow fleet (disable one component everywhere)

Use when the owner says "turn off <component> in all jobs" or "comment it out" across hundreds of workflow files.
Measure first, change second, and verify structurally — a YAML file that parses can still be semantically broken.

## 1. Inventory by SEND SURFACE, not by keyword

A keyword grep over workflow names over-reports badly. Classify every hit into one of:

| shape | example | action |
|---|---|---|
| a real send step | `- name: Post summary to Discord` + webhook env | disable it |
| a send inside a script | scanner step receives `WEBHOOK_URL` env; the post happens in Python | empty the env key — the script guards on it |
| an already-gated step | `if: ${{ vars.FEATURE_ENABLED == 'true' }}` | check whether the variable even exists |
| a comment / doc string | `# delivery removed 2026-...`, `# Could add webhook here` | leave alone |
| a proper noun in content | "platforms: Reddit, Discord, Twitter" in a research workflow | **never touch** — it is data, not delivery |
| an input declaration | `workflow_call: secrets: WEBHOOK_URL:` | remove the declaration, do not empty it |

Parsing the YAML and walking `jobs[*].steps[*]` beats line greps for the first pass, but the strict "is this a real
send?" test is textual: does the step reference a webhook env/secret or call a `*notify*` / `*webhook*` script/action.
A step *named* "...Discord..." that actually runs a scanner is not a sender.

**Check whether the gate variable exists before believing a gate works.** A fleet-wide `vars.FEATURE_ENABLED == 'true'`
guard is inert when the repository variable was never created — measure it via the Actions variables API rather than
assuming the guard is live, and say so, because it changes the size of the job.

## 2. Empty the value; do not comment the key

Replace the value in place:

    DISCORD_WEBHOOK_SANDBOX: ""  # Discord delivery disabled (owner directive)

Commenting the whole `KEY:` line is the tempting move and it breaks two structures:

- **nested mapping children are orphaned.** A `workflow_call: secrets: KEY:` whose value is `{required: false}` leaves
  `required: false` dangling, and actionlint reports `secret of workflow_call event is scalar node but mapping node`.
  If you must comment a key, comment its deeper-indented children with it.
- **an `env:` block can end up with no keys at all**, which actionlint rejects as `expecting ... mapping value for "env"`.

A `workflow_call` secret also cannot be a scalar: `KEY: ""` is invalid there. Delete the declaration (key + children)
instead.

Why emptying works: senders in this family already guard on emptiness — `if [ -n "$WEBHOOK" ]`,
`if [ -z "$WEBHOOK" ]; then echo skipping`, `webhook = os.getenv("WEBHOOK_URL")`. An empty value makes the send a no-op
without deleting message text, and one line per file reverts it.

## 3. Verify with three checks, not just "it parses"

1. **PyYAML parse every modified file.** Necessary, not sufficient.
2. **Structural diff against origin:** no step may gain an empty `env` mapping; no `run:` body and no `with:` block may
   change. Compare parsed structures, not text, and remember unnamed steps collide on `(job, None)` in a naive match —
   pair them by index or by their `run` hash.
3. **Line-for-line accounting:** insertions == deletions and every changed line mentions the target component. A change
   that also touches unrelated lines has over-matched; find it before committing.

Expect a separate lint job (`actionlint`) to catch what PyYAML cannot. Read its `--log-failed` output and fix the exact
file:line it names; do not re-run the whole sweep blind.

## 4. Re-doing a failed bulk edit

`git checkout -- <path>` restores **HEAD**, which after your first commit is *your* broken attempt — not origin. If the
first pass was committed and pushed, reset deliberately before redoing:

    git checkout -f -B <branch> origin/main

Then re-apply the transform and force-push the branch (it is your own branch). Verify with `git diff --stat` that the new
pass is line-for-line before pushing again.

## 5. Stragglers are expected

After the sweep, a scan will still find the component in files ending `.yml.disabled`, `.yml.retired`, or in `with:`
inputs of unrelated actions. Check the extension before calling it a miss: GitHub does not execute non-`.yml` files, so
those are already inert. Report them as such instead of editing dead files to make a counter reach zero.
