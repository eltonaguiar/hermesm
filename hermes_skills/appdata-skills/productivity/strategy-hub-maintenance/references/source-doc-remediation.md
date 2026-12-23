# source_doc missing — remediation decision table

The hub's regen pass (`tools/strategy_hub.py`, "source_doc integrity pass") collects every
row's `source_doc` and checks `os.path.exists(os.path.join(ROOT, sd))` where `ROOT` is the
fte repo root. Missing paths are published in `validation_errors` and shown on the page as
"validation errors (N)". Everything below is about making that path resolve **honestly**.

## Decide the fix kind per missing path

| Situation | Fix kind | Action |
|---|---|---|---|
| The real file exists elsewhere in the same repo | path_correction | Edit the submission rows' `source_doc` to the real path (e.g. `investments/live-monitor/research/live-vs-research.html` → `live-monitor/research/live-vs-research.html`). Do not duplicate a 40KB doc. |
| The real source code exists on disk outside the repo (scratch/diag/etc.) | real_copy | Copy the real, runnable files into the repo at the referenced path and import/syntax-test them. Prefer this over any stub when the artifact is code. |
| A generator-produced output file (sweep JSON, registry .py) has a surviving generator | create_stub_or_regenerate | Regenerate the output with its generator if cheap and safe; otherwise create a valid stub (valid JSON / valid Python) that copies evidence verbatim from the surviving submission and marks everything else `<uncertain>`. |
| Nothing survives anywhere | create_stub | Create an honest stub: document what the path was supposed to hold, where the surviving rows/evidence live, and mark reconstruction `<uncertain>`. NEVER fabricate numbers. |

## Rules that prevent re-investigation

- For `.py` stubs that are IMPORTED by the generator (e.g. `research/theory_registry_2026_12_03.py` via `load_registry()`): the stub must be valid Python and must expose the exact symbols the generator expects (e.g. `THEORIES = []`, `RECONSTRUCTED = True`) so the import does not crash regen. Empty-but-importable beats invented content.
- For `.json` stubs: must parse as strict JSON; include only evidence copied verbatim from surviving submissions, everything else `<uncertain>` or null.
- Compound `source_doc` strings (`a.py; b.py`) fail the existence check even when both files exist — flatten to one existing path in the submission, or create both files at the exact referenced paths.
- After fixes: regen (`python3 tools/strategy_hub.py`), then assert `validation_errors == []` in the regenerated `strategies_hub.json` before committing.
- If upstream agents have already cleared the errors by emptying `source_doc`, you still lose nothing by adding the real provenance files — but verify the current hub state first; do not assume the errors are still present.
