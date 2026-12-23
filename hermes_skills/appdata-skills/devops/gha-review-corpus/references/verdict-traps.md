# Verdict traps — three ways a corpus produces confident wrong labels

## 1. Probe or producer?

A **probe** curls a first-party endpoint and prints the JSON it gets back. Its numbers are the server's payload, not
the run's output. A **producer** computes in Actions and can be blamed for what it emits.

Read the `run:` body. `curl`/`requests` against its own domain plus a print of the response = probe.

Probe rows are judged only on their own wiring, and the wiring has two failure shapes worth citing:

- an alert step written `if: failure()` cannot fire when the payload itself says `CRITICAL` but parses cleanly —
  the alert path is keyed to the one condition a degraded-but-parseable response never produces;
- a blanket `|| echo "$RESULT"` on every call swallows a failed request and exits 0, so "the endpoint was down"
  and "the endpoint said nothing" look identical.

So `30d: 0 trades`, `signals=0 saved=0`, `Win Rate: 4.6%` are **not** that workflow's defect. The finding belongs to
the endpoint and the ledger behind it. Charging a probe with its upstream's data quality is a category error, and it
hides the real one (the alert never fires).

A probe also produces nothing in the repository. Never claim `GREEN_VERIFIED` for one on the strength of a
"successful" run; the honest label is the value of the monitoring it does, plus the blind spot it cannot see.

## 2. Counting tools that use `git ls-files` cannot see new files

A review-document counter reading tracked paths reports the same total through repeated `--write` runs while new
`reviews/*.md` sit untracked on disk. Stage first (`git add`), then measure. If the number still has not moved, diff
tracked-vs-on-disk before concluding the tool is broken — the tool is usually right.

Corollary: a growth warning ("more items than the published figures") after staging means the published snapshot is
one commit behind, not that anything was deleted.

## 3. A `--self-test` copy has no `.git`, and helpers may raise `SystemExit`

Gate self-tests copy the tree to a temp dir without version control. A repo helper that runs `git ls-files`
signals that with **`raise SystemExit(...)`**, which derives from `BaseException` — so `except Exception` does not
catch it and the process dies before any filesystem fallback executes.

Pattern that works:

```python
try:
    files = helper.tracked_files(root, repo)
except (Exception, SystemExit):      # SystemExit is NOT an Exception
    files = scan_filesystem(repo)    # same files, no git required
```

And when the corpus tree is genuinely absent from the copy, **keep the value already published** rather than baking
a zero. A zero makes the unmodified control copy fail its own `--check`, the self-test then reports "the untouched
copy already fails, so the test proves nothing", and CI reads that as a broken gate rather than a broken fixture.

The general rule: a self-test must fail on the perturbed copy AND pass on the clean one. If the clean copy fails, fix
the measurement path before touching the assertion.
