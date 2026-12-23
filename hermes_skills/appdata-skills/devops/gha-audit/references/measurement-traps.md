# Measurement traps when auditing CI

Every number a CI audit publishes is a claim about a population. These are the ways the population silently
stops being the one you think you measured. Each item is a rule, the mechanism behind it, and the check that
settles it — one API call or one parse, almost always cheaper than the re-derivation it saves.

## Population and denominator

- **Derive every population from ONE live enumerate, never from a stored field.** Stored `workflow_state`,
  stored YAML copies and stored metric exports are snapshots and drift in *both* directions. A workflow marked
  `disabled_manually` can have completed runs in the window you are measuring; a `.retired` file can still have
  a stored YAML that inflates a cron census. Whenever a rate's denominator came from a snapshot, the rate is
  wrong by an unknown amount. Check: `GET /repos/{r}/actions/workflows?per_page=100` (page until short) and
  join on live state.
- **Count what the runner loads, not what is stored.** A census over `WORKFLOWS/*/latest/workflow.yml` includes
  retired and not-in-API rows. Filtering on a stored state field is better but still a snapshot. Report the
  number with the timestamp and the source (`live API` vs `stored rows`), and if a filter was applied, say which.
- **Two copies of one artifact means the gate certifies only the copy it reads.** When a freshness check reports
  "0 stale", confirm *which path* it reads before quoting it. A legacy duplicate that nothing refreshes can rot
  silently while the gate stays green, and any tool reading the other copy describes code that no longer exists.
  Check: compare the two paths byte-wise and count the disagreements.
- **Zero findings can mean "nothing to look at".** A scan that reads a missing file gets `""`, matches nothing,
  and reports clean. Assert the input exists; report a missing input as UNKNOWN, never as clean.
- **Report per-population failure rates separately by trigger.** Job-less runs (`failure` with
  `jobs.total_count == 0`) are a distinct class — `RUN_NOT_STARTED` — and they concentrate on `push`. Counting
  them as workflow failures inflates every rate while consuming ~0 minutes, so failure rate and wasted minutes
  must not come from the same population without saying which.

## Timing

- **`run_started_at == created_at` is not evidence of an immediate start.** For a queued run, both fields are set
  at creation and the queue delay appears only in `job.started_at`. Comparing `run_started_at` to `completed_at`
  will describe a 10-minute step as 51 minutes and invite a false "doubled cost" or "concurrency broke"
  conclusion. Use `job.started_at` for every duration and every queue-wait figure.
- **A serialised writer's dispatch run delays production.** Where a workflow holds a concurrency group with
  `cancel-in-progress: false`, a manual validation dispatch occupies the group for its full runtime and pushes
  the next scheduled run back by that much. Dispatch just *after* a scheduled run, not just before one.

## Parsing and reading

- **Parse the block; never substring-match a config key.** `'queue: max' in file_text` is true when the phrase
  survives only in a comment documenting its removal. Match a real key (`^\s*queue:`) or load the YAML/JSON and
  read the structure.
- **A truncating diagnostic can manufacture a defect.** Slicing a line for display (`line[:120]`) cut the closing
  `}}` off a valid expression and made it look like a syntax error. Slice for readability, then re-read the raw
  line before reporting anything as broken.
- **A collection that prints as a list of names is probably a dict.** `for c in data["checks"]` iterates keys, so
  every value looks like a bare string. `KeyError: 0` on the same collection is the tell. Read values, not keys.
- **Heredoc bodies hold the commands.** A security or capability read of `lftp -f /tmp/script`,
  `python3 - <<'PY'`, or `bash <(curl ...)` sees only the invocation. Read the body before judging what a workflow
  can do — otherwise four read-only probes look destructive.
- **`ok: true` may mean "the check ran", not "the check passed".** Health payloads often keep the verdict in a
  nested field (`data.threshold_pass`, `data.tier`) while `ok` only reports execution. Anyone filtering on `ok`
  sees all-green. Read the field that carries the verdict, and say which field you read.

## Edits and attribution

- **After any string-level edit, assert the specific new text exists.** `str.replace` silently returns the input
  unchanged when the anchor's indentation differs (embedded Python inside a `run:` block sits at step indent), and
  the file still parses, still has the right job count, and still passes a syntax check. A green parse is not a
  landed edit. Grep for a string only the new code contains.
- **Attribute a fix by its patch, not by memory.** `GET /pulls/{n}/files` shows which PR actually contains a
  given string. A run dispatched before a merge cannot validate it, and bundling two changes into one PR makes it
  easy to credit the wrong one — check before writing "validated".
- **Validate at the commit the run actually used.** Confirm the run's `head_sha` is the merge commit (or a
  descendant) and that the target file *at that sha* contains the change, before reading its log as evidence.
- **Replacing a literal with a secret reference has a precondition: the secret exists.** Verify in a log where
  that secret is already referenced — GitHub renders a set secret as `***` and an unset one as empty, and the
  downstream symptom is a URL ending in `key=` with nothing after it. Merging the replacement before the secret
  exists converts working calls into empty-key calls; that is a regression, not a fix, and the exposed literal is
  still in history until it is rotated.

## Cost

- **Cost = runs per day x median duration, never runs per day.** A 100-times-a-day workflow that takes 12 seconds
  costs less than one 12-times-a-day workflow taking 54 minutes. Rank by runner-hours; a frequency ranking points
  at the wrong workflows. Compute medians from up to a dozen recent completed runs and show `asked/day`,
  `median`, `fail%` and `h/day` together so the arithmetic is checkable.
- **A long-running job is worth decomposing by step before touching cadence.** Step durations localise the cost
  (a single sync step at 12-17 min of a 54-min job is a different fix from cutting the cron), and they turn
  "reduce frequency" into "remove the latency, keep the cadence".

## Clones

- **Never quote `git log` or a commit count from a shallow clone.** `git log -1 -- <path>` returns the shallow
  boundary commit for every file below the horizon, so every file appears to have changed at the same instant,
  `git show --name-only` lists the whole tree as added, and `%P` is empty. That reads as a fleet-wide revert and
  is pure artifact. Check `git rev-parse --is-shallow-repository` first, and make any freshness tool refuse a
  shallow clone rather than publish boundary timestamps.

## Reporting

- **Stamp timestamps from the clock, not from the previous stamp plus an estimate.** Hand-advancing a UTC label
  between cycles drifts by tens of minutes and mis-orders the corpus.
- **State the unit next to the number.** `121.8 minutes/day x 5` is 10.2 runner-hours a week, not 609; the
  unit slip is invisible until someone compares it to a calendar.
- **When a claim is withdrawn, say which claims and why, in place.** Correct the sentence that misled rather
  than appending a correction underneath it, and name the method that produced the false figure so the reader
  can check the replacement the same way.
