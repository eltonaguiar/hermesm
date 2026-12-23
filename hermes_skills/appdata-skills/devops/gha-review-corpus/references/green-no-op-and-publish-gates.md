# Green no-ops, and the two-file verdict publish story

## A secret that does not exist is an empty string, not "unset"

`${{ secrets.X }}` for a *missing* secret renders as `''`. So `os.environ.get('X', default)` in a
script never applies its default, and the code runs on an empty base.

Log signature (urllib): `Invalid URL '/regime.php?action=...&key=***': No scheme supplied. Perhaps you
meant https:///regime.php?...`. With requests it is a `MissingSchema` error, or a request to `https:///`.
Scripts catch it, print "failed or returned no data", and exit 0 — every downstream step no-ops inside
a **green** run.

Adjudication steps that worked:

1. `gh secret list` and read the WHOLE list for the name; a missing secret is not a stale secret, and
   confusing the two produces a wrong root cause (the same trap as an unpaginated secrets API page).
2. Grep the log for the job's own env dump: `SM_API_BASE:` followed by nothing is the empty-string render.
3. Reproduce in one line: `SM_API_BASE="" python -c "import config; print(repr(config.API_BASE))"`
   against the repo's config module. The fixed version prints the default; the old expression prints `''`.
4. Prefer the in-repo precedent for the fix — e.g. `${{ secrets.X || 'https://literal/fallback' }}`
   already used by a sibling workflow — over inventing a new mechanism.
5. Prove it end to end with `workflow_dispatch` on the fix branch and cite a real side effect
   (`POST ingest_regime: OK {...}`, `POST update_position_sizing: OK {'inserted': 1}`), not the check's
   exit code.

A guard step is the durable part: fail when the base is not `http(s)://` so the class cannot recur
silently. `os.environ.get(k) or default`, applied after `.strip()`, is what makes whitespace safe too.

## Claim mismatch: named action, verifier body

When a workflow's *name* claims an action (deals-refresh, deploy, sync) but its jobs only verify, a green
badge measures the verifier, not the named work. Verdict it on that gap, and separate measured facts from
inference:

- measured: there is no refresh step; the API reports `Last updated: <old date>`; N expired rows are still
  served as active; the warning exits 0.
- not measured: whether that timestamp is maintained or a static literal in the PHP. Say so.

## Publishing a verdict change touches two files

`INDEX.json` feeds the gate; `data/workflows.json` feeds the page. `check_verdict_consistency.py` fails
the moment the two disagree on a verdict, so a rebuild alone is not published.

```
tools/build_index.py --repo-dir <corpus-dir>
tools/refresh_page_data.py --root <repo-clone-root> --write
tools/refresh_page_data.py --root <repo-clone-root> --check   # must print: page data current
```

Arg shapes differ and guessing costs a round trip:

- `validate_corpus.py <corpus-dir>` — positional.
- `check_verdict_consistency.py --root <repo-clone-root>` — the clone root that contains
  `eltonaguiar/<repo>/`, NOT the corpus subdir (passing the subdir yields
  `INDEX.json not found at .../eltonaguiar/<repo>/eltonaguiar/<repo>/INDEX.json`).

After editing a meta, expect the validator's INFO counters to move: `GREEN_VERIFIED rows cite no run id`
drops by exactly the rows you evidenced.
