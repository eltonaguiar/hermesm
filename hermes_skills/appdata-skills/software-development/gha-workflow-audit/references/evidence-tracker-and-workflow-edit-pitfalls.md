# Evidence rules, tracker integrity, and workflow-editing pitfalls

Depth for the false-success hunt: what proves a verdict, how to keep the tracking sheet honest, and the
YAML/GitHub traps that break a "disable this step" change.

---

## 1. What counts as evidence for a verdict

A run's conclusion is a claim about the process. The log is evidence about the product. Decide from the log text.

| Verdict | Evidence needed |
|---|---|
| GREEN_VERIFIED | a `[main <sha>]` commit line, `Wrote/Saved <path>`, `upserted N rows`, or an artifact upload with a size |
| SILENT_FAILURE | green badge + product absent/skipped: `not found - skipping`, `skipped`, `0 picks` with no file, `Status: FAILED` printed but not asserted |
| PARTIAL_PUBLISH | output produced, publish step failed while the job stayed green (`All 8 push attempts failed` logged as "non-fatal") |
| RED | run failed, or a traceback / `exit 1` in the log |
| MASKED | job green while ONE component silently fails (a missing module kills the ML half; one asset class dead) |
| INSUFFICIENT_EVIDENCE | no step output at all — only runner boilerplate and teardown |
| BY_DESIGN | cannot run by construction: `disabled_manually`, dispatch-only while counted as scheduled |

**A commit proves the producer ran, not that the consumers did.** For any workflow with more than one write path,
read each step's outcome. Two false-GREENs in one session were exactly this: a circuit breaker iterating the wrong
JSON node (`win_rate` vs `win_rate_pct`, a 0-45 threshold against a 0-100 field) and DB-write/resolution steps sitting
under `continue-on-error: true`. Both had honest commit lines.

### Four traps that manufacture false verdicts

1. **`::error` in a log is usually guard SOURCE, not a failure.** Shell `case` arms and `print(f"::error ...")` lines are
   echoed when the script is printed. Count them and you produce a false RED. Read the line: source reads
   `echo "::error::..."`, an execution reads `##[error]`.
2. **Comments describe OLD bugs.** A `##[group]Run` block can contain `# "No module named yfinance"` as documentation of a
   bug that was already fixed while the job installs yfinance two lines later.
3. **Artifact-only products have no commit.** `Artifact <name> has been successfully uploaded! Final size is N bytes` is a
   product; a commit-based heuristic calls these no-ops.
4. **Stale evidence beats nothing but loses to fresher runs.** When two review files disagree, compare RUN IDS, not file
   mtimes. A `REVIEW-EVIDENCE-<date>.md` citing an older run id must not outrank a later review; two verdicts flip when
you read the newer run.

Additional checks that pay for themselves: an empty run vs a broken run is indistinguishable where the step is
`continue-on-error` (a legitimate empty run has no product either) — label it, do not guess. And a workflow whose
product IS a verdict (gate, breaker, audit, threshold) is only GREEN if you read the verdict line, not the commit.

---

## 2. Tracker (spreadsheet) integrity

### Audit the population before trusting the denominator
Workflow files carry the truth about triggers; the sheet carries someone's summary of them. Before quoting "N scheduled
workflows", verify each row:

- row says `schedule` but the YAML has no `schedule:` key (only `workflow_dispatch` / `push` / `workflow_run`) -> the row
  is misclassified; it belongs in the non-scheduled surface with `BY_DESIGN`, and every "scheduled coverage" percentage
  computed from the sheet is inflated by that row;
- row has no workflow file in the repo at all -> retired or deleted; check for a `.yml.disabled` / `.yml.retired` variant
  before deciding;
- `disabled_manually` in the Actions API is evidence in its own right: such a workflow cannot run, so GREEN is never
  right and `UNCLAIMED` is misleading (nothing can claim it).

### A verdict cell is not a review
Count rows whose note is short enough to be a restatement of the badge (e.g. "recent runs success"). That count is the
real remaining work, and it is the number to quote — not the count of rows with any verdict. Report both, labelled.

### Reading and writing the sheet
- Reading is cheaper through the CSV export than through a connector: `https://docs.google.com/spreadsheets/d/<id>/export?format=csv&gid=<gid>`
  returns the whole tab unauthenticated when the sheet is link-shared. Parse it with `csv` for counts; do not eyeball.
- Row numbers drift between exports by a row or more. **Re-export immediately before writing** and derive row indexes from
  that same payload; never reuse a plan built from an earlier export.
- Other agents restructure the tab under you (columns renamed, new columns appended). Resolve columns **by header name**
  from the fresh export, never by fixed index, and re-check before a write batch.
- Writes are one exact range per call, and a tool call batches a limited number of them (10 for the googledrive connector).
  Budget cell-writes as `rows x columns` and batch in tens.
- Verify after writing by re-exporting and diffing the specific cells; a `success: true` per call is not proof the right
  cell holds the right value.

---

## 3. Editing workflows to disable a component

When asked to disable something repo-wide (a notification channel, a step class), prefer emptying the input over deleting
the step:

- **Set the env key to `""` with a trailing reason comment** rather than commenting the key out. Commenting a mapping key
  orphans its nested children (`required: false` under a `workflow_call` secret) and can leave an `env:` block with zero
  keys — both are structural errors that lint rejects.
- **A `workflow_call` secret must be a mapping, not a scalar.** `SECRET: ""` under `workflow_call.secrets` fails lint
  (`secret of workflow_call event is scalar node but mapping node`); remove the declaration instead.
- **Check what already gates the behaviour.** A step gated on `vars.X == 'true'` where `X` is not a defined repository
  variable has always been false — those steps are inert and need no edit. Enumerate repo variables before writing.
- **NotEmpty guards make emptying safe**: `if [ -n "$WEBHOOK" ]`, `if [ -z "$WEBHOOK" ]; then ... skipping`,
  `os.getenv(...)` all no-op on an empty value, so the message text survives and the disable is reversible.
- **Find the bypass**: a secret interpolated directly inside a `run:` script (`curl "${{ secrets.X }}"`) is not covered by
  an env mapping. Grep for `secrets.<NAME>` after the sweep.
- Run the repo's own linter and confirm a rollup of all-green before merging; lint caught both structural mistakes above
  that a YAML parser accepted.

---

## 4. GitHub secrets and credential work

- **Paginate.** The secrets endpoint returns 30 per page; a repo can hold ~100. Concluding "this secret does not exist"
  from page 1 is a false negative — pass `per_page=100&page=N` and keep going until a page is short.
- **There is no secret history.** Writing a secret is irreversible from the outside: you cannot read the old value back and
  cannot restore it. Before overwriting credentials that a live host consumes, get the correct pair confirmed, or make the
  write an explicit, risk-accepted decision — never a guess.
- **`gh secret set` needs REST.** When REST core quota is 0 it fails even though GraphQL is healthy. Working around a 0
  quota: `git push` for repo writes, GraphQL (`gh pr view/merge/list`) for PR state, the CSV export for the sheet, and
  wait out `reset` for anything else.
- **Verify a credential by its effect, not its presence.** For a DB password: connect AND read (a real row count), because
  authentication can succeed against an empty schema. For a repo secret: dispatch a workflow that consumes it and read the
  log for the secret-present marker (`VAR: ***`) plus the success line.
- **Map secrets from code, not from names.** Grep the modules for which database/env each secret feeds before writing;
  near-synonyms (`DB_PASS`, `DB_PASSWORD`, `MYSQL_PASSWORD`, `AUDIT_DB_PASS`) often all point at one canonical DB, stated
  in a docstring.

---

## 5. Live-host checks that beat log archaeology

An endpoint returning HTTP 200 with an HTML `<b>Parse error</b>` or `{"ok":false,...}` is a failure the workflow badge
cannot see. When a scheduled job calls a PHP/Python endpoint, curl the endpoint and read the BODY:

- same error with a valid key, a wrong key, and no key -> not auth, a code/deploy fault;
- an empty 500 body usually means a PHP fatal with `display_errors` off — an include or DB connect failing inside a config
  file the deploy step generates from secrets;
- deploy workflows that "verify" by requiring 200 will keep failing on any endpoint that legitimately requires auth; check
  whether the verifier sends a key before treating its failure as a deploy failure.

Shared hosting runs old PHP. On a PHP 5.2 host, PHP 5.3+ syntax is a **parse** error and one parse error kills every
path in the file: the short ternary `?:`, `??`, `[]` short arrays, `::class`, closures using `$this`, and `__DIR__`
(which on 5.2 is a bare string, not a constant — use `dirname(__FILE__)`). A repo-side test for this class can exist and
still miss a line; scan the deployed files directly with a regex for those constructs before blaming credentials.
