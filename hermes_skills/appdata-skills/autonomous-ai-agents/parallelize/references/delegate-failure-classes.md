# Delegate failure classes and the stability split

Name the failure class before retrying — the fixes differ, and retrying the wrong knob burns a round.

| symptom | real cause | fix |
|---|---|---|
| `N keys are paused` in <120 s | concurrent fan-out; each child burns many calls / fleet pool pause | fewer children; parent backfill for mechanical units; do not re-roll a third route |
| `HTTP 422: None of your available models support all requirements (vision, tools, or context size)` at spawn | the option resolves to a model lacking tool-calling or the required context window on that route — capability, not transport | do NOT re-dispatch unchanged on the same option; pick a different model family or backfill in-parent |
| `conversation too long for <model>` in 1-7 s | pinned id resolves to a relay with a far smaller window than the catalogue claims | pin an id with a measured window |
| refused at spawn with a model list | typo / unknown option name | the validator is right; fix the token |
| 401/402 on `:free` ids | credential or funding, not capacity | check the key, never the model |
| 404 `model_not_found` / `Model '…' is disabled` | upstream retired the id | probe the exact string; repair the route id in BOTH the pacer map and delegation option map |

Rules that follow:
- A 422 at spawn (under ~2s, api_calls ~0-1) is a route-capability failure, not reasoning — the
  task never started. Re-dispatch on a DIFFERENT model family or backfill in-parent.
- When a batch serves a user deliverable (report, page review, COMS note), the stability split is
  part of that deliverable: state how many routes delivered vs died, the error class per death
  (429 pool / 422 capability / 404 dead id), and how much was parent-backfilled. The reader sees
  the fleet health behind the results.
- Parent-backfilled outputs get a distinct `*_parent.json` name so a late-arriving child file
  neither collides nor is clobbered; record the route + error class in the artifact's note field.
