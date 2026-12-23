# Data-surface gates: bake, parity, direction, verification

A published page is several surfaces that must all say the same thing. This is the recipe for keeping
them honest with code rather than with care.

## 1. Enumerate the surfaces before touching any of them

For one fact ("how many workflows are disabled") there are usually five:

| surface | who reads it | failure mode |
|---|---|---|
| authoritative JSON (e.g. `INDEX.json`) | scripts, gates | derived, can lag its sources |
| the file the page fetches (`data/*.json`) | the page's JS | written by a different code path |
| KPI cards / tables (JS-derived) | humans | recompute at load, may be right |
| prose sentences, definitions tables, `<pre>` prompt blocks | humans AND **every machine reader** | hand-typed, drift silently |
| the copy-paste agent prompt | agents, pasted elsewhere | overrides everything else |

No-JS readers (crawlers, the context builder that feeds your own agent prompts) see ONLY the static
text. A stale fallback is worse than no fallback: nothing distinguishes it from current text.

## 2. Bake the literals (cards, prose, prompt)

1. Give every published number its own element with a stable id:
   `<div class="v" id="c-art-logs">5,839</div>`, `<span id="c-prose-folders3">427</span>`
   (spans work inside `<p>`, `<td>` and `<pre>`; `textContent` still copies cleanly).
2. One `expected(root) -> {id: text}` function computes every value from the same JSON the page fetches.
3. `--bake` rewrites each id's text only (regex on `<tag ... id="X" ...>...</tag>`), never structure.
4. `--check` exits 1 when any id's text differs from `expected()`.
5. `--self-test` lives **inside the tool**: copy page + data files to a temp dir, assert the clean copy
   passes, perturb one literal, require a failure. A shell heredoc at column 0 breaks the workflow file,
   and a `/tmp` fixture is unprovable across an MSYS→native handoff.

Watch the return-code polarity: `main_check()` returns 0 for OK. Write `if ok_before != 0:` — a first
version used `if not ok_before:` and fired on success.

If a value is expensive to compute (walking the tree), measure it in the counter tool and publish it in
the data file instead. Walking `WORKFLOWS/` inside `expected()` made the self-test fail, because the
fixture copies only the page and `data/*.json`.

## 3. Parity gate between two published files

Two files carry the same fact and are written by different code paths, so gate their agreement:

```python
def norm(state):
    s = str(state or "").strip().lower()
    if s.startswith("disabled"):      # disabled / disabled_manually / disabled_inactivity / disabled_fork
        return "disabled"
    return s

# fail on: row-count mismatch, slug only on one side, differing normalised state
```

- Normalise label synonyms; a relabel is not a disagreement, a different state is.
- Fail on a row that exists on only one side (that is how 13 workflows vanished from an inventory).
- `--self-test`: perturb one row's state in a temp copy and require exit 1.
- Wire `--self-test` then the real run, both as CI steps.

## 4. Direction matters in the diff

Append-only corpora grow while you sleep. Compare against the published figures and split:

- **shrink** → `::error::` + exit 1. Evidence was lost; that is a real defect.
- **grow** → `::warning::` + exit 0, naming `field recorded X now Y` and telling the reader to `--write`.

A strict equality gate on growth goes red every few minutes and teaches everyone to ignore red — which
is the failure this whole corpus exists to prevent. When you invert the rule, update the fixture in the
same commit, or CI fails on the gate's own self-test.

## 5. Verify the deployed reader, not the commit

1. `gh api repos/O/R/pages/builds?per_page=3` — wait for `status: built` on your SHA.
2. Fetch with a cache-buster (`?v=<epoch>`). The CDN can serve the pre-fix HTML for minutes after
   Pages reports built; a plain fetch is not evidence either way.
3. Check the static path: grep the served HTML for the new value and for the ABSENCE of the old string.
4. Check the JS path in a real browser: `typeof myHelper === 'function'`, the computed counts, and a
   filter applied — because a helper that was never deployed and a helper that is deployed but unused
   look identical in the served text.
5. Check the data path: `fetch('data/x.json?cb=' + Date.now(), {cache:'reload'})` and count the field's
   vocabulary. This is what separates "the page is stale" from "the data says something new".

## 6. Reconcile against the live API

When an inventory disagrees with `/actions/workflows`, do not adjust totals — find the rows that are
missing and add them, with an explicit kind and a note, then rebuild. Confirm the arithmetic: the
missing rows' states should equal the gap exactly (4 active + 9 disabled explained 385→389 and 36→45).
