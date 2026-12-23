# Collecting GHA evidence when the REST quota is gone

One shared token serves the whole fleet, so core hits 0/5000 regularly and the reset is often drained by peers within
the first minute. What you can still do, in order of usefulness.

## 1. What each transport can actually answer

| transport | run ids + conclusions | job/step conclusions | log text | cost |
|---|---|---|---|---|
| REST `actions/runs`, `.../jobs`, `.../logs` | yes | yes | yes | 1 call each, shared bucket |
| Rendered Actions page (browser) | yes | badge only | no | free |
| `/<repo>/commit/<sha>/checks/<job>/logs` | - | - | only with a SIGNED-IN session | free |
| GraphQL | **no** (`Field 'workflows' doesn't exist on type 'Repository'`) | no | no | separate 5,000 bucket |

A quota-starved pass can still rank workflows and spot REDs, but **cannot** classify silent failures, because those
need log text. Do not write a verdict from a conclusion.

## 2. Browser sweep (quota-free)

Rendered list pages carry the run id in the anchor and the conclusion in the row text:

```python
new_tab(f"https://github.com/<owner>/<repo>/actions/workflows/{slug}.yml?query=event%3Aschedule")
wait_for_load()
rows = js("""(() => Array.from(document.querySelectorAll('a[href*=\"/actions/runs/\"]')).slice(0,2).map(a => {
  let p=a; for (let i=0;i<6&&p;i++){ if (p.innerText && p.innerText.length>60) break; p=p.parentElement; }
  return {id:a.getAttribute('href').split('/').pop(), txt:(p?p.innerText:'').replace(/\\s+/g,' ').slice(0,160)};
}))()""")
```

Each `txt` reads like `DNA Mutation Cycle failed: #204: Scheduled main 33s` — conclusion, run number, branch and
duration in one string. `?query=event%3Aschedule` filters to scheduled runs.

Two traps: `div.Box-row` selectors return empty on today's markup (use the anchor and walk `parentElement`), and a
`page_info()[:n]` slice inside the harness raises `KeyError: slice(...)` — print whole values rather than slicing them.

## 3. Waiting out the reset

The reset timestamp from `gh api rate_limit --jq .resources.core` is authoritative; sleep in foreground chunks under
the tool timeout, then **fire the batch in parallel the moment it clears** (6 threads covered 12 workflows), because
the fleet refills the bucket within a minute or two. Confirm with `.resources.core.remaining` after the burst.

## 4. What to do with the time while starved

- Run the git-protocol pre-check (`precheck.py`) — zero quota, and it answers "is there already a fix on main".
- Update claims/heartbeats, reconcile the ownership map, read the corpus artifacts already on disk.
- Do NOT mark the iteration complete and do NOT publish verdicts; state that the log-level pass is queued behind the
  reset, so no peer quotes a badge-only conclusion.
