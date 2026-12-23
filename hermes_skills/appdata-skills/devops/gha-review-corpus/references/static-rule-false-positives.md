# Static-rule false positives — what a YAML-only scan cannot see

Every rule that reads only workflow YAML will mis-grade the four shapes below. Check each before quoting a rule's
count as truth; when a fix narrows the rule, also record the size of the correction so the published number is not
left standing at its old value.

## A static rule reads the stored copy, which drifts

Every YAML-only rule reads `WORKFLOWS/<slug>/latest/workflow.yml` — a **snapshot**, not a mirror. Re-measure against the live
tree before a count goes out:

```
python tools/refresh_workflow_yaml.py --check   # current / stale / no-file-on-main
python tools/refresh_workflow_yaml.py --write   # refresh copies + meta.evidence
```

`WFY_SELFTEST_SRC=<clone>/.github/workflows` points the tool at an existing checkout instead of a fresh sparse clone — the
supported way to run it offline or cheaply. Measured once in one pass, a page claiming `3 stale` held **187 of 440**; the
differences were real code (`cancel-in-progress` flips, added step ids, a retry-shape rewrite), not whitespace. So (a) a
finding drawn from a snapshot can describe last week's code and re-report a fixed defect as live, and (b) a freshness claim on
the page is itself a number that needs measuring. Re-run the scan against live main and quote that result; publish the
corrected staleness beside the old figure.

## Anchor identifier regexes — a path is not a reference

A pattern like `secrets\.([A-Za-z_][A-Za-z0-9_]*)` with no **leading** boundary matches inside a longer token. A workflow
that runs `tools/check_literal_secrets.py` therefore reports a reference to a secret named `py`, because the path's tail is
`_secrets.py`. The damage is not cosmetic: four such fabricated hits arrived flagged as NEW and turned a stable gate red,
and an allowlist seeded with invented entries goes on hiding real defects behind them.

- Anchor with a negative lookbehind — `(?<![A-Za-z0-9_])secrets\.(\w+)` — and verify both directions before believing it:
  the path yields nothing, while `${{ secrets.REAL }}` and a `a || b` fallback still yield every name.
- The same hazard applies to any `prefix.name` scan: filenames, `steps.<id>.outputs`, `needs.<job>.result`.
- Publish the correction with both figures and name what survives: "137 → 134 findings, 4 → 1 new", plus whether the last
  one is real. Over-reporting costs the same trust as an inflated count.
- A finding that appears the moment a new file lands is more often the rule than the file. Read the flagged text before
  reading the rule's verdict.

## Strip comments before reading any YAML value

A regex over raw YAML matches commented-out values. `# - cron: '*/15 * * * *'` sitting above an active `'2 */6 * * *'` yields
~96 expected runs/day that do not exist, which then contradicts a correct earlier figure and looks like a regression. Remove
`#`-to-end-of-line before parsing crons, paths or keys, and attach "comments stripped" to every cadence number.

## `.gitignore` plus `git add -f` is a bloat generator

A commit step that force-adds a path listed in `.gitignore` defeats that rule by design — the ignore entry usually came from a
bloat lockdown, and the workflow re-adds the file every run. Detector: intersect committed artifacts with `.gitignore`, then
size it (`git cat-file -s origin/main:<path>`) and count its history (`git rev-list --count origin/main -- <path>`). An
artifact a few hundred KB large committed hourly produces ~10 MB/day of uncompressed objects for output that may have zero
readers. Cutting cadence (hourly → 6-hourly) preserves the series and its history; dropping the commit changes retention, which
is the operator's decision, not a maintenance edit.

**Commit cadence is not workflow cadence.** A workflow can fire hourly and still produce one commit, because the commit step
lands only when the bytes changed. Ranking artifacts by the cron of the workflow that stages them therefore invents volume: a
state file staged by two hourly workflows read as "183 commits/day" and held **1 commit in total**. Measure the artifact, not
its stager — `git log --since=<iso> --format=%h origin/main -- <path>` for commits in the window,
`git rev-list --count origin/main -- <path>` for lifetime, `git cat-file -s origin/main:<path>` for size — and rank on
`commits × size` with the window stated.

## Per-run scratch is not a shared artifact (duplicate-producer)

A relative `tmp/`, `.tmp/`, `tmpdir/` path written by several workflows is **not** a collision unless some workflow
stages that exact path (`git add`). Each run gets its own checkout, so two workflows writing `tmp/audit/result.json`
read it later in their own job and never interfere. The tokeniser already exempts absolute scratch (`/tmp/x`,
`${RUNNER_TEMP}/x`) for this reason; relative scratch needs the same exemption, and the exemption must lift the moment
the path is staged, because that is what makes it a repo artifact.

Check before believing a collision: does either workflow commit that exact path, or upload it under a literal
artifact name? Date-stamped commit paths and timestamped artifact names produce no collision.

## Browser readers are consumers (orphan-artifact)

A JSON that the dashboard loads at runtime is consumed. A workflow-only reference graph cannot see `fetch()` in a page,
so it flags every payload the UI renders. Before calling an artifact orphaned, grep the page/script tree for its
basename:

```
git grep -l -E 'a\.json|b\.json' -- '*.html' '*.js' '*.php' '*.ts'
```

One call for all candidates, then read the returned files to confirm. If git is unavailable the rule must behave
**as before** (flag it), never silently pass.

Expect a large correction: the orphan count fell by roughly half once client-side readers counted. Publish the new
number beside the old one and say the earlier figure was over-reported — a rule that shrinks must not leave its old
total standing on the page.

**A state file its own writer reads back is not an orphan.** Ephemeral runners lose the checkout between jobs, so state that
must survive to the next run has to be committed — and then the writer is its only reader by design. Read the writer before
filing "0 non-writer readers": a module doing `load(state)` → mutate → `save(state)` under a cap
(`MAX_HISTORY_ENTRIES = 720`, a ring buffer) is bounded state persistence, not a dropped artifact. What is fair to question is
the **cadence**, and only with its consequence stated — a coarser sample changes the series' resolution (720 entries at
6-hourly spans 180 days, not the 30 the cap's own comment documents). The existence of the write is not the finding; retention
and resolution are the owner's call, so publish the numbers and name the revert path instead of trimming someone's history.

## Dash-leading tokens are flags, not paths

`> "updates/${DATE}-strategy-scorecard.md"` splits inside `${...}` and yields `-strategy-scorecard.md`. A path never
begins with `-`; skip dash-leading tokens in artifact extraction, or a flag becomes a phantom orphan.

## A proximity window counts neighbours, not facts

Scanning for a masking idiom (`upload ... || true` followed by an unconditional success echo) with a fixed character
window (`(lftp|curl -T|rsync|git push).{0,200}?\|\|\s*true`) matched **4** workflows. Requiring the discard on the **same
logical command line** — after joining backslash-continued lines — cut it to **3**, and reading those cut it to **1**:

- real hit: two `curl -T ... --insecure || true` uploads, then `echo "Files deployed"`;
- `sudo apt-get install -y lftp >/dev/null 2>&1 || true` — an **install**, not an upload;
- `lftp ... > /tmp/listing.txt 2>&1 || true` plus `} | lftp ... || true` — a directory **listing** and a cleanup prune,
  while the three artefact uploads in the same file carry no `|| true` at all.

Rules:

- Join continuations first (`line.rstrip().endswith('\\')` → concatenate), then require the discard on that joined line.
  A window that spans statements cannot tell which command the `|| true` belongs to, and the nearest one is usually
  incidental (`tail ... || true`, an installer, a listing).
- Classify every surviving match by reading it, and publish the corrected number with the near-misses named. Quote the
  larger first number only as the size of the correction, never as the finding — an inflated count costs more trust than
  no count.
- Report `continue-on-error: true` as a **surface, not a defect count**. It appears in roughly one workflow in six, and it
  is correct on install/optional steps. It only matters where the step's own failure *is* the signal, which is judged per
  row — so publish the number as a sampling frame and say so.

## The name does not describe the work

A workflow named `Deploy <something>` may run the trading pipeline, the TP/SL tracker, a health check and the audit
trail push. Before proposing any frequency cut, read the step list and measure delivered runs (runs in the last 24 h,
success/fail counts) — never the name and never the cron alone. Half-hourly TP/SL marking is load-bearing: a missed
cycle is a late fill.

## Frequency reducibility: ask "is the output read", not "is the cron frequent"

Method that survives the name problem:

1. Parse every `schedule:` cron from the tree and compute expected runs/day (no API cost).
2. Build the set of workflows whose **every** written artifact has no reader.
3. Intersect. High cadence **and** unread output is the only defensible cut list.

The result is usually small — the busy half-hourly scanners tend to have readers, and the abandoned jobs tend to be
weekly. Say that plainly instead of inventing a scheduling win.

## A freshness-bounded index makes its consumer fail open

Symptom: a field is `None` on **every** row of a published payload. Cause is usually not missing code but a loader
that refuses stale input:

```python
MAX_INDEX_AGE_HOURS = 25.0   # load_index() returns {} when older
```

With `{}`, the stamping helper returns False and the consuming gate returns "allowed" — so the guard silently passes
everything and the field stays null. Before concluding the feature is unwritten, read the loader's freshness bound and
the index file's `generated_at`, and check whether **any** workflow rebuilds it (`git grep` over `.github/workflows/`).

**Never refresh such an index just to populate the field.** Build it from the current payload first and print the
verdict it would produce; if the fresh index blocks everything, the refresh is a product decision that belongs to the
operator, not a maintenance edit. Ship a report-only step that states the age and both consequences, and leave the
switch alone.

## Never let a subprocess-resolution failure be swallowed

A bare `git` can resolve to a shim that dies with `PermissionError [WinError 5]` once `cwd=` is set; wrapped in
`except Exception: return set()` the rule becomes a no-op that prints nothing and looks like it ran. Resolve an
explicit binary (`$GIT_BIN`, then `/usr/bin/git`, then `C:\Program Files\Git\cmd\git.exe`), and when the scan cannot
run, emit a `::warning` rather than returning empty in silence.

## Parsing is not validation — duplicate YAML keys

PyYAML accepts duplicate mapping keys (last one wins), so a workflow with two `env:` blocks in one step parses fine
locally and is rejected by GitHub:

```
could not create workflow dispatch event: HTTP 422: Invalid Argument - failed to parse workflow:
(Line: 222, Col: 7): 'env' is already defined
```

Validate every workflow you touched with a Strict loader that raises on a repeated key; a successful `yaml.safe_load`
proves nothing about acceptance. Read the step's keys after editing — `continue-on-error` and `env` can sit **after**
`run:`, so header-only scans miss them.

## A gate whose two branches say the same thing cannot fail, and has no mask to find

Mask rules look for a **discarded exit status** — `continue-on-error`, a trailing always-succeed fallback, an `outcome`
written but never read. A step can fail to gate with none of them present:

```bash
if [ "$status" = "200" ]; then
  echo "   $url ($status)"
else
  echo "   $url ($status)"      # identical arm
fi
```

Both arms print the same line and the step ends, so it succeeds whether the target is live or 404. Nothing in the YAML
looks masked, which is why a mask-rule count can reach zero while steps like this remain — and why the count reaching zero
is not evidence the population is clear.

- **Test branch parity, not just the presence of a mask.** For every `verify` / `check` / `probe`-shaped step, confirm
the failure arm either exits non-zero or emits `::error`. A step that only re-prints the value it tested is decoration.
- **These surface from the verdict side.** A row promoted to GREEN while its own review still says defect points at the
step that was certified: follow the contradiction into the step rather than reconciling the row first. Reading the two
branches is how an impossible gate gets found at all.
- **Encode the shape in the rule when you fix one.** A gate that cannot fail and carries no marker will otherwise return
to the count as green forever, and the next pass will re-certify it.
- Same class, one level up: a `::warning` that names a real condition but never exits non-zero. The condition is
  reported, nothing acts on it, and the workflow stays green through it.
