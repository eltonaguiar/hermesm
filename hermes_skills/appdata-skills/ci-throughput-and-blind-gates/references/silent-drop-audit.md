# The swallow-a-unit family

One defect shape, found repeatedly in generation pipelines: a unit of declared output disappears
because the code that failed chose to log instead of emit. The artifact then looks complete.

## The shape

```python
for rid, fn in REGISTRY:          # the declaration: N units are promised
    try:
        rows = fn()
    except Exception as e:
        print(f"{rid} ERROR {e}")
        continue                  # <- the unit is now absent, not empty
    doc["units"][rid] = rows
```

Symptoms to grep for, in the writer that produces the artifact (not module-wide):

- `except …: continue` or `except …: pass` inside the loop that accumulates the document.
- A `continue` that fires *before* any status/verdict assignment (see the ordering rule in SKILL.md).
- A helper that returns `[]` on a missing input, so the unit is recorded as "measured zero" instead of
  "could not measure".

## Two failure paths that are NOT the same defect

Distinguish them explicitly, because fixing one silently converts it into the other:

| input state | outcome | row in the artifact |
|---|---|---|
| dependency absent (cache file missing) | helper returns `[]`, guard returns early | unit **present with n = 0** |
| dependency present but malformed (wrong header case, renamed column) | exception → swallowed | unit **absent entirely** |

Fixing only the exception handler moves path 2 into path 1; fixing only the parse still loses the unit
when the dependency is missing. Change both, and decide on purpose what "could not measure" should
look like in the output.

**Tell which path ran from the artifact's shape.** A file holding 3 of 7 declared units is path 2 (units
absent); one holding 7 with four at `n = 0` is path 1. That deduction needs no log.

## Assertions that cover the whole class

1. **Registry equality.** `assert len(doc["units"]) == len(REGISTRY)` on every run, and in a test where
   one unit is made to raise. One assertion catches every future swallow, including ones added later.
2. **Emit the failure as data.** On exception, still append the unit with a terminal status
   (`BLOCKED_ON_DATA`), `n = 0` and `error: "<Type>: <msg>"`. The count of units then always equals
   the count of declarations, and a reader can tell "failed" from "does not exist".
3. **Derived counts need an observable bound.** For every computed count, name something in the data it
   cannot exceed and assert it. Measured case: a cluster count of `1` was published for rows whose
   trades spanned up to 361 distinct dates — `n_clusters <= distinct_entry_dates` would have failed
   every one of them, and because the significance statistic was derived from clusters, 25 rows and
   ~3 % of the board silently lost their `t`. The bound is data-checkable, so it needs no oracle.
4. **A statistic needs a minimum n.** `t_iid = -17.89` at `n = 2` is arithmetic printed as a measurement.
   Hide or refuse a derived statistic below the sample it presumes.

## Producer/consumer schema contracts

When several tools write the same cache directory, the *last writer* decides whether readers work.
Count the producers and what each one guarantees:

```
for each file that writes <cache>/:  record (path, whether it renames columns to a canonical case,
                                      whether it asserts the schema, whether it writes the index)
```

Measured: 6 producers of one panel directory — four enforced lower-case OHLCV by
`rename(columns=str.lower)`, one wrote capitalised `Open/High/Low/Close` with no volume, one wrote a
mixed header with `index=False` (no `Date` column at all). One producer asserted its own output; the
rest did not. The reader keyed on `r["open"]` therefore worked against four files and raised `KeyError`
against the other two, and which exception you got depended on which tool ran last.

Fix shape: **one writer helper** that emits the canonical schema, **one reader** that asserts the
required columns and raises with the file path plus the actual header, and a test per producer against
a stub frame. Case-insensitive parsing is a mitigation, not a contract. A filename resolver does not
help — it resolves spelling, not headers.

## Reporting a census without inflating it

A pattern grep produces more hits than defects. Report the split: `24 files scanned, 12 with the
pattern, 42 sites, of which N drop a declared unit`. Say plainly that most matches are benign parse
guards; naming the honest ratio is what makes the remaining count credible.

## A third outcome: the unit is present but rewritten

Dropped and empty are not the only shapes. A unit can survive with its content silently changed — the
equivalent of a data rewrite with no error anywhere. Measure it with a monotonic invariant on the payload:

```
for each row: max(exit_ts) must be >= its value at the previous regen
```

Measured: between two regens of one artifact, 6 rows' latest exit moved **backwards** (one by five sessions)
while 6 held and 3 advanced a day. Only two trades were actually lost; four rows kept their count and had
their closing dates re-dated — a reader comparing the two versions sees different history for the same
trades. The split was by asset class, which points straight at the producer: the equity/bond ETF panels
regressed while the FX feed advanced.

Report a backwards move as a **data incident**, not a refresh, and publish a per-symbol max-date table each
run so a stopped feed is visible before it rewrites anything.

## Step-level: the exit code nobody reads

An orchestrator that calls tools one after another turns the same defect into a process-level one: the tool
fails, its `returncode` goes nowhere, the run continues, and the artifact is simply *smaller*.

```python
run([sys.executable, "tools/unblock_rules.py"], "unblock_rules.py")      # return value discarded
freshness_ok = run([sys.executable, "tools/panel_freshness_gate.py"], …)  # the only one checked
```

Count both: the `run(` calls, and how many results reach an `if`. Measured: **13 calls, 1 used, 12
discarded** — and the discarded set was every step that writes the submission/registry files, plus two
audits invoked `--warn-only`. A crashed producer and a producer that found 3 of 7 declared units then leave
the same artifact and the same green run; that is how 455 trades stayed missing through dozens of regens.

The exit code is the weak assertion here. Assert the post-condition on the **file**
(`len(doc["units"]) == len(REGISTRY)`), which catches a crash, a silent success and a partial write with one
check. Where a step can legitimately find fewer units, have it emit each one as `BLOCKED_ON_DATA` with its
error text rather than omitting it.

A `--warn-only` flag means the check cannot fail anything. Count those separately and say so plainly: an
estate with two ledger audits and zero blocking ones is not audited, however green the runs look.

## A terminal status is as fragile as a timestamp

Between two regens, rows carrying `RETIRED` — a state no computation reproduces — came back as
`BLOCKED_ON_DATA`, because the regen read a submission whose trades had been zeroed and re-derived status
from that. An `n ≥ 25 → n = 0` check misses it entirely: the count moved, the terminal state reverted, and
every gate passed.

Assert monotonicity of the status rank across two regens, alongside the count: a row may not move down from
a terminal state without an explicit override recorded beside it. `RETIRED` is the one rung a regeneration
should never be able to move, and nothing downstream restores it, because the evidence that justified it is
the same evidence the regen just destroyed.

## Re-run the count after the fix

A remediation can add an instance of the family it closes. Fixing an ordering defect introduced a new early
exit whose status assignment was implicit (correct behaviour, wrong shape), taking the structural count from
2 to 3 — and the guard that should have caught it only existed in the open PR, not on the branch. After any
fix to this function, re-run the same counter and quote the new number; "the two known exits are closed" and
"the count is now zero" are different claims.
