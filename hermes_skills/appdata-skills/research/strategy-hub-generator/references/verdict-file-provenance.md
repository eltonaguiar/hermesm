# Generated status/verdict files with provenance

The hub's published status is asserted in several places at once (a reduction doc, a bootstrap JSON, a window
manifest, a status page). When each restates the numbers, they drift and a missing convenience key reads as
"zero survivors" rather than an error. The fix is one generated file that CANNOT be assembled from a partial
input set, plus a test that notices when its sources move.

## Shape of the generator

Four sources, all required: the convention/funnel counts, the bootstrap survivor ids, the measurement-window
manifest, and the gate status. `build_verdict.py`:

1. loads each source and records `sha256` + byte size;
2. **refuses to write at all** (exit 2, nothing created) if any source is missing or unparseable — a
   `VERDICT.json` assembled from three of four inputs is the same defect class as the four restatements it
   replaces, only harder to spot;
3. emits sorted keys, `indent=1`, LF endings, and **no wall-clock field by default**; `--stamp-time` adds
   `generated_utc` and deliberately gives up byte identity;
4. stamps the input hashes under `inputs: {name: {sha256, bytes}}`.

## Shape of the test

`test_verdict_consistency.py` must fail on all four of these, not just the first:

| condition | expected |
|---|---|
| a source's sha256 no longer matches the stamp | FAIL "hash drift" |
| a stamped source vanished | FAIL "source vanished" |
| an id named in the verdict is not in the canonical trade table | FAIL naming the ids |
| a fresh regeneration differs from the published bytes | FAIL "regeneration differs" |

Filter ids properly: dict keys like `rows` / `schema` are not strategy ids. Accept ids from the survivor list,
the `windows.rows[].strategy_id` field, and dict entries whose value carries `first_trade` — never from raw key
enumeration, or the test fails on the word `rows`.

## Four scenarios that prove it (run all four, quote the output)

1. **No sources present** — the state of a repo where the sources were never committed: builder exits 2 listing
   every missing file and writes nothing.
2. **Build twice** — second run byte-identical (print the byte count once); test passes with
   `N stamped sources match, ids resolve, regeneration is byte-identical`.
3. **Mutate one number in one source** — test FAILS with both *hash drift* and *regeneration differs*; after a
   rebuild it passes again. This is the proof the file is not hand-maintained.
4. **Add an unknown id** to the survivor list — test FAILS naming that id.

A pattern that only demonstrates (2) is a serialization test; only (1)+(3)+(4) make it a provenance test.

## Where this applies

Any "single source of truth" JSON that a page or prose quotes: verdict files, readiness pages, gate stamps,
quality baselines. The same three rules transfer — refuse on missing input, stamp the input hashes, keep the
output byte-stable — and the page then reads the generated file instead of restating its numbers.

## Wire the builder into the regeneration path

A builder that only exists as a standalone script gets run once and forgotten; attach it to the recurring
wrapper that already regenerates the sibling artifacts (e.g. the monthly status run), right after the source
artifacts are written and before the render step. Each scheduled run then re-derives the verdict and exits
non-zero on build failure, so a hand-assembled file cannot age silently between CI runs.

## Pitfall: do not declare the sources exist because the card says so

Enumerate the repo tree before promising regeneration. A tree dump is one call (`git/trees/main?recursive=1`)
and answers "are the four sources actually committed?" in seconds; in the measured case the answer was **0 of
4** in both repos, so the builder correctly refuses on the published trees and the honest deliverable is the
tool plus that finding, not a regenerated file.
