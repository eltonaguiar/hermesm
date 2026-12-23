# Annotation and frequency forensics

Methods for turning a log/annotation dump and a cron table into findings that survive re-checking.

## Annotation taxonomy: find one root cause behind N warnings

Collect raw log text first, then normalise every runner annotation and count **shapes**, not messages:

```python
s = re.sub(r"^\S*?Z\s*", "", line).strip()      # strip the runner timestamp
s = re.sub(r"##\[(warning|error|notice)\]", "", s).strip()
s = re.sub(r"https?://\S+", "<url>", s)
s = re.sub(r"\b[0-9a-f]{7,40}\b", "<sha>", s)
s = re.sub(r"\b\d+(?:\.\d+)?\b", "<n>", s)
```

Then rank by `(count, distinct workflows affected)`. A shape that appears in dozens of workflows is almost
always **one bug in one shared script**, not N problems — go read the emitter before writing N findings.

- **Count only real annotations.** Workflow YAML heredocs and `run:` bodies are echoed into logs, so a plain
  `"##[warning]" in text` or a bare substring count overstates massively. Test `s.startswith("##[warning]")` /
  `s.startswith("##[error]")` after stripping the timestamp, and be aware the *source line* of the emitting
  script is also in the log — it is not an event.
- **Warnings can be true and useless.** When a shared-token 429 becomes a `::warning::` in every pushing
  workflow, the loudest annotation in the estate is noise. Fix the emitter, not the 24 consumers.

## A check that consumes the resource it checks

A preflight that validates a token with `GET /repos/{repo}` spends one unit of core REST quota to ask whether
quota exists; when the token is drained it 403s, gets classified as a rate-limit, and the workflow warns in
every consumer. Probe `GET /rate_limit` first (documented as **not** counting against the limit):

- `resources.core.remaining == 0` -> emit `::notice`, skip the billable call, proceed with the git operation
  (git protocol does not draw REST quota);
- `remaining > 0` -> run the existing validation unchanged so a genuinely bad token still fails fast;
- probe fails / unexpected shape -> quota unknown -> old path.

Parse defensively: `core = (d.get('resources') or {}).get('core') or {}` must return empty for missing keys,
`null`, and non-JSON alike.

## An untyped membership test is a type error that reads as a finding

`k not in p` means dict-key membership for a dict, **substring** membership for a str, and element membership
for a list. A validation loop that loads a JSON *object* and does `for i, p in enumerate(obj)` iterates the key
NAMES, so a key-presence check silently becomes a substring test.

- **Fingerprint:** the reported "missing" set varies per index in a way no data would produce — e.g. `n` is
  absent only at the indices whose key name happens to contain the letter n. That alternating pattern is proof
  you are iterating keys; replay the old logic against the live file and it reproduces the log exactly.
- **Fix shape:** resolve the real list first (`raw.get('top') or raw.get('picks') or raw.get('all_scores') or []`),
  `continue` on any non-dict, and print how many items were actually inspected — otherwise "no warnings" keeps
  reading as "checked and complete".

## Gates that cannot fire: five distinct mechanisms

Before reporting that a workflow "passes", establish that its check **ran** and **could have failed**. These five
look different in the YAML and are identical in effect.

### 1. A `paths:` filter naming a path git does not track

A `paths:` entry is a claim that the path can change. If the file is gitignored, it never appears in a diff, so a
`pull_request` filter on it can only match a force-add — and a `push` filter can never match at all.

```bash
git check-ignore -v <path>          # exit 0 means the filter is decoration
```

Confirm against run history: a guard with no runs for months is `NEVER_RAN`, not passing. Do not "fix" it by
changing the trigger — **a CI job cannot read an ignored file either.** The two real fixes are to un-track the
ignore, or move the comparison into the writer that owns the file (refusing a shrink at write time, with an
explicit exemption for the legitimate prune path). Record the reasoning in the file header before leaving it
in place; deleting it erases the fact that a guard was intended.

### 2. A guard step with no `if:` that another step is supposed to depend on

A step with no condition is auto-**skipped** the moment any earlier step fails. If a later step gates on
`steps.<id>.outcome != 'failure'`, a skipped guard passes that test — so the one case the guard exists for is
the case where it cannot veto.

```yaml
- name: Guard                 # no if: -> skipped when an earlier step fails
- name: Deploy
  if: always() && steps.guard.outcome != 'failure'   # skipped != failure -> deploy runs
```

Fix: give the guard `if: always()`. It then reports `success` or `failure` and never `skipped`, so the gate is
meaningful, while the other step's `always()` keeps its own intent (publishing must not depend on a commit
succeeding). Do **not** flip the gate to `== 'success'` when the sibling's `always()` is deliberate — that
resurrects the stale-artifact problem the `always()` was added to solve.

### 3. A comment that describes a control nobody wired

"Fails the build to stop X reaching the dashboard" is a claim, not a mechanism. Verify by grepping for the
dependency, not the prose:

```bash
rg -n "needs:|workflow_run" .github/workflows/<file>.yml   # is anything downstream?
rg -n "<artifact-name>" --type py --type yml .             # does a consumer exist?
```

If no workflow lists it under `needs:`, no `workflow_run` names it, and no generator reads its output file,
the gate is documentation. Correct the comment (do not silently implement a policy change), and state both
legitimate remediations: wire it, or make it cheap and stop calling it a gate.

### 4. Every step masked, so the badge means "something changed"

`python … || echo "step failed (non-fatal)"` on every compute step converts every crash into exit 0. If the only
unguarded step is the final `git commit`, then **green means "at least one file changed", not "any step
succeeded"** — and its 0 % failure rate is a property of the masking, not of health.

- Count masked steps before ranking a workflow by failure rate; an all-masked workflow cannot produce a
  meaningful failure rate and belongs in its own class, not in the green column.
- Legitimate optionality belongs once at job level (`continue-on-error: true`), where the runner records it —
  not laundered step by step.

### 5. Two surfaces that disagree, with no gate between them

An index/registry file and the per-item evidence beside it can contradict each other indefinitely: the index
says `GREEN_VERIFIED`, every review document says a defect verdict. Nothing fails, because validators check
*corruption* (invalid JSON, conflict markers), not *agreement*.

- Gate on agreement: read the verdict tokens out of `<item>/reviews/*REVIEW*` and fail when the index claims
  success while the evidence never does (a document that itself states success is not a contradiction — it
  recorded the promotion).
- **Baseline known debt** in an explicit allowlist with a reason per entry, so the gate is green on what is
  recorded and red on what is new. A permanently red main trains reviewers to ignore red; a gate that fails
  only on drift keeps its signal.
- A broken baseline file must return a distinct exit code (e.g. 2), never silently disable the gate.

### 6. A signal whose own syntax is invalid

An annotation the runner cannot parse is plain log text: it renders as an ordinary line and the step still
succeeds. GitHub parses `::warning::message`, `::error::message`, `::notice::message` — a space before the second
pair of colons (`::warning ::msg`) is inert.

```bash
rg -n '::(warning|error|notice) ' .github/workflows/   # any hit is a dead annotation
```

Check this on any workflow whose only failure signal is an annotation. An inert warning inside a step that also
carries `continue-on-error: true` leaves a detected defect with **no** way to surface and the run green. Fix the
syntax; leave the masking alone only if failing the run is deliberate, and state which of the two you changed.

**Rule:** a control that cannot observe the state it guards, or cannot fail, is not a control. Verify: the path
is tracked and reachable by the trigger, the guard step actually executes, a consumer is wired, the step can
exit non-zero, and the two surfaces are compared.

## Frequency and cost: three measurements that are easy to get wrong

### It is the sum of the crons

- Each `on.schedule[*].cron` entry spawns its **own** run, so a workflow's rate is the sum over its crons.
- Derive frequency from **cron**, never from run counts. Run counts measure *attempts*: push/dispatch/retry runs
  inflate them, and a schedule changed mid-window leaves a stale figure that can be off by 20x.
- Multi-cron is not automatically drift. `grep 'event.schedule'` before deleting any cron: workflows that branch
  on the matching schedule string use extra crons as a **scheduler multiplexer** (scan / health / resolve each on
  their own cadence). Deleting the "redundant" ones silently removes whole functions while every badge stays green.
- Sum across the estate to a single number (e.g. "N scheduled runs/day") — it makes cadence cuts discussable.

### Cron dispatch delay defeats minute-level staggering

Measure it before treating cron placement as collision control: for each run, the delay is minutes from the most
recent scheduled slot to `created_at`. On a repo with hundreds of scheduled workflows the distribution is wide
(median near 10 minutes, p90 near 25, maxima near an hour; roughly half the runs start >10 min late).

- A stagger **smaller than the median delay** is not a stagger: slots three to five minutes apart land in the
  same minute about half the time, which is exactly the collision the staggering was meant to prevent.
- Quote a cadence as `N minutes + median delay`; consecutive runs of an `:M,:M+30` workflow can be 20 or 40
  minutes apart.
- A tick with no run 10–15 minutes after its slot is **normal**, not missing. Do not open an incident on it.
- Real levers: separate the hour band, serialise in-job with a lock, or run fewer/bigger jobs. Adding cron
  entries to "spread load" multiplies the runs that can coincide.

### Cancellation is a cost, not a saving

Classify a busy workflow's runs as success / cancelled / failure before optimising it, and record the mean
duration of cancelled runs as well as completed ones.

- With `cancel-in-progress: true`, any push arriving while the job runs discards that job's work. If the job's
  duration exceeds the trigger interval, cancellation is **guaranteed** for most triggers, and each cancelled
  run still burns its partial duration.
- Compute the split (e.g. a quarter success, a third cancelled, a third failed) and the median interval between
  triggers; if the interval is shorter than the duration, the workflow is structurally unable to complete and
  the fix is the ratio (shard, or don't run the full suite on every push), not the concurrency key.
- `cancel-in-progress: false` is usually wrong for this shape too: arrival faster than service grows the queue
  without bound.

**Quantify it as utilisation.** `rho = service time / cron interval`. `rho < 1` is stable with headroom; `rho >= 1`
means the backlog, not the latency, is what grows — measure the worst observed wall-clock (queue wait + job) and say
how many runs per day fall behind. This turns "the dashboard feels stale" into a proposal: a cadence change that
lands `rho` around 0.7 (halving the frequency halves the ratio), or a job cut that brings service under the interval.
Quote both inputs (`cron 180 min` vs `service 180-261 min`) so the arithmetic is checkable, and keep the two
producers you compared side by side — one at `rho 0.24` (healthy) and one at `1.0-1.45` (unstable) shows the test
discriminates rather than condemning everything.

## Two run-level facts that keep defect stats honest

- **failure + 0 jobs, `created_at == updated_at`** = startup failure (invalid workflow file, bad `uses:`, blocked
  event), not an execution defect. Exclude these from failure percentages; never cite them as a red run.
- **`concurrency: queue: max` is real** (up to 100 pending per group, incompatible with `cancel-in-progress: true`,
  which is a validation error). Do not "fix" it out of a workflow because it looks invented. On a workflow whose
  wall-clock approaches its own cron interval, `queue: max` is the **mitigation**: default `queue: single`
  replaces the pending run, so ticks vanish silently and the loss is invisible.

## Verifying what you landed

Verify a landing against the git object, not a CDN: `git show origin/main:<path>` (or the API's commit endpoint)
is authoritative within seconds, while `raw.githubusercontent.com` can serve the pre-change file for a minute after
the push. A "my change is missing" conclusion from raw content alone is usually a cache artifact — check the
object before re-editing or reverting.
