# A gate goes red on its own fixture, not on the data

Shape: a writer/gate module starts refusing to publish and a test that builds a minimal in-memory registry
fails with the gate's own refusal message ("refusing to publish … fix the measurement, not this page",
"no horizon block … (run --stamp)", "does not reproduce from the filed evidence"). The instinct is to soften
the gate. Usually the fixture is stale: it predates a requirement the gate gained.

## Order of checks

1. **Run the gate's own checker against the SHIPPED data before touching anything.**

   ```bash
   python tools/<gate_module>.py --check     # e.g. "OK 8 horizon block(s) reproduce from the filed evidence"
   ```

   A clean result on the real registry proves production data is fine and moves the defect to the test.
2. **Read the failure to see which input the gate wants.** The message usually names it: a missing block, a
   block that must re-derive from filed evidence, a denominator that must match a declared family count.
3. **Stamp the fixture with the gate's own derivation — never hard-code the derived values.**

   ```python
   from tools import <gate_module> as gm

   def _registered(tid):
       test = {"id": tid, "family": "FUTURES", "rule": "r", "gate": gate,
               "forward_start": "2026-12-01"}        # the filed input the derivation needs
       test["horizon"] = gm.derive(test, declared_at="2026-12-01T00:00:00Z")
       return test
   ```

   Hard-coded `end_date`/`horizon_days` constants drift the moment the module's MIN/MAX clamps change and
   turn one red test into a slow-motion fixture war.
4. **Do not relax the gate to satisfy a fixture.** Its refusal is the behaviour under test; weakening it to
   reach green re-opens exactly the defect the gate was added for.

## Verification to quote

- Whole file before: `1 failed, 22 passed`; after: `23 passed in 2.02s` (run the file, not just the test).
- Gate checker on shipped data: `--check` → OK with a block count.
- Diff scope: `git diff -- <the test file>` — one fixture, no matcher or threshold edits.

## Related trap

A test that passes after a *threshold* change is not the same finding as a fixture fix. When a page or trader
filter matches 0 of N rows ("18 active picks, 0 pass score>=70 + LONG"), that is a separate strategy defect —
log the counts and report it separately instead of quietly lowering the bar inside a plumbing fix.
