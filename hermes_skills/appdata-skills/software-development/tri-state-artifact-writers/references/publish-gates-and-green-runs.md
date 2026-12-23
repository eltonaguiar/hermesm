# Publish gates, green runs, and frozen surfaces

Depth for rule 10 (a verdict must read the flag that decides publication).

## Three states a generated artifact can be in

| state | flag (typical) | what it proves |
|---|---|---|
| step ran and exited 0 | `steps.<id>.outcome` | nothing about the artifact |
| artifact rewritten | `regen_ok` / mtime / diff | the producer worked |
| artifact **published** | `canonical`, `hub_canonical`, `gate.outputs.publish_ok` | the commit step accepted it |

A verdict that checks the first two and not the third reports SUCCESS for a run that froze the published
surface. The commit step's refusal branch is usually explicit (`echo "Stale ... blocked from this commit"`) and
then continues to publish incident artifacts, so the job ends green.

The fix is one check appended to the run-level verdict, reading the same output the commit step reads:

```yaml
if [ "${{ steps.gate.outputs.hub_canonical }}" != "true" ]; then
  echo "::error title=not published::the artifact was regenerated but the gate did not certify it,
    so the commit step refused to publish it and the published surface stayed on its previous version.
    A green run here means the surface froze, not that it advanced."
  exit 1
fi
```

## Verify the edit on readback, not on the push response

Re-fetch the file at `?ref=main`, `yaml.safe_load` it, assert the new check is present, assert the edited step
is still where it was in the `steps` list, and compare staged bytes to the readback for exact equality. Also
assert the line-ending style survived (`"\r\n" in text`) — a YAML file that was LF and becomes CRLF shows up
as a whole-file diff and obscures the real change.

## Detection recipe (two API calls)

```python
# 1. when did the published artifact last move?
c = gh("commits?path=<artifact path>&per_page=1")[0]     # sha, commit.committer.date
cut = c["commit"]["committer"]["date"]

# 2. how many producer runs concluded success after that moment?
runs = gh("actions/workflows/<file>/runs?per_page=30")["workflow_runs"]
after = [r for r in runs if r["created_at"] > cut]
print(sum(1 for r in after if r["conclusion"] == "success"), "green, artifact unmoved")
```

Two or more green runs with an unmoved artifact sha is a defect, not bad luck. Go to the newest green run's
log and grep the commit step for its refusal string (`Stale`, `blocked`, `skipped`, `nothing to commit`).
The conclusion field is not the discriminator — the log line is, because the same commit step is green on both
the publish path and the refusal path.

## Budgets and retries: over budget is not hung

Read where `MAX_TOTAL_SECONDS`-style budgets are checked:

- checked **before each retry attempt** → one attempt may still add its own fetch, pull and push, each capped
  separately, so a step starting just under budget runs to roughly budget + sum(per-op caps). By design.
- checked inside every loop iteration and passed to the sleep → tight bound.

Compare elapsed time against the *script's* worst case, never against a remembered duration from an older,
smaller tree.

## Concurrency: measure the branch, not the run rate

```python
c = gh("commits?per_page=40")
ts = [parse(x["commit"]["committer"]["date"]) for x in c]
gaps = [(ts[i] - ts[i+1]).total_seconds() for i in range(len(ts)-1)]
median(gaps), sum(1 for g in gaps if g < 60), len(gaps)
```

Workflow-run frequency is a different, typically order-of-magnitude smaller number: one run can commit several
times, and non-workflow bots commit too. Quoting run frequency as "push rate" explains a lost push race with
the wrong number.

## Refusal is the safety, the silence is the defect

Withholding a non-canonical artifact is correct — publishing it is worse than freezing. Never relax the
refusal branch; add the signal that makes the refusal visible.
