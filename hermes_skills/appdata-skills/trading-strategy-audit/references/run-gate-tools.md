# Running a repo's own gate/audit tool from origin/main

When a gate verdict (PBO, Gate-1 PIT, T4T, etc.) is claimed RED / GREEN / UNAVAILABLE, verify it by RUNNING the repository's own tool against fresh origin/main sources — not by trusting a committed report JSON (it may be stale) or a worker's summary (self-report).

## Recipe

1. **Fetch the tool + all its sibling imports from origin/main** (branch may lag; use the API, not a local checkout):
   - `gh api repos/O/R/contents/tools/<tool.py>?ref=main -H "Accept: application/vnd.github.raw"` → write to a scratch dir.
   - Grep the fetched file for `from tools import` / `import` lines; fetch EVERY sibling module it imports (e.g. `index_constituents.py`, `registry_measure.py`, `panel_paths.py`, `strategy_frontier_loop.py`) the same way. Missing a sibling gives `ModuleNotFoundError` at runtime.
2. **Copy the committed data the tool reads** into the scratch tree at the relative paths it expects (e.g. `data/cache/hub_scan/`, `data/cache/index_constituents/`). Use the repo's own committed data so results reflect main, not a generated local cache.
3. **Run with the scratch dir as cwd.** If the tool does `from tools import X`, the scratch `tools/` dir MUST contain an empty `__init__.py` — otherwise Python resolves `tools` to a different package on sys.path (e.g. Hermes' own `tools`) and fails with `ImportError: cannot import name`.
4. **Interpret honestly:** a tool that prints `membership_available: false` or `UNIVERSE_DEPENDENT` is reporting a real data gap, not a broken tool — stop and record the gap (what data is missing, how to generate it) instead of declaring the check inconclusive.

## Pitfalls

- `pit_universe_check.py` reads its universe from cache dirs; if only a tiny committed panel exists (3 symbols), the verdict is `UNIVERSE_DEPENDENT` by design — that IS the finding, not a failure.
- Pair every verdict with the `generated_at` timestamp from the tool's own JSON output.
