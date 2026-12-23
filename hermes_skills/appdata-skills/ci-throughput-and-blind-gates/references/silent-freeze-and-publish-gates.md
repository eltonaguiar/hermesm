# Publish gates and silent freezes

Depth for the SKILL.md rule "A green run that publishes nothing".

## The three states a generated artifact can be in

A run that generates an artifact passes through three distinct gates, and each has its own flag:

| state | flag (typical) | what it proves |
|---|---|---|
| step ran and exited 0 | `steps.<id>.outcome` | nothing about the artifact |
| artifact rewritten | `regen_ok` / file mtime / diff | the producer worked |
| artifact **published** | `canonical`, `hub_canonical`, `gate.outputs.publish_ok` | the commit step accepted it |

A verdict step that checks the first two and not the third reports SUCCESS for a run that froze the
published board. The commit step's refusal branch is usually explicit — e.g. `echo "Stale hub blocked from
this commit ..."` — and then continues to publish the incident artifacts, so the job ends green.

The fix is one check appended to the run-level verdict, reading the same output the commit step reads:

```yaml
if [ "${{ steps.gate.outputs.hub_canonical }}" != "true" ]; then
  echo "::error title=not published::the artifact was regenerated but the gate did not certify it,
    so the commit step refused to publish it and the published surface stayed on its previous version.
    A green run here means the surface froze, not that it advanced."
  exit 1
fi
```

Verify on readback, not on the push response: re-fetch the file at `?ref=main`, `yaml.safe_load` it, assert
the new check is present, assert the edited step is still where it was in the `steps` list, and compare the
staged bytes to the readback for exact equality. Also check the line-ending style survived (`"\r\n" in text`)
— a YAML file that was LF and becomes CRLF shows up as a whole-file diff.

## Detection recipe: green runs since the artifact's last commit

This finds a masked publish path in two API calls.

```python
# 1. when did the published artifact last move?
c = gh("commits?path=<artifact path>&per_page=1")[0]          # c["sha"], c["commit"]["committer"]["date"]
cut = c["commit"]["committer"]["date"]

# 2. how many producer runs concluded success after that moment?
runs = gh("actions/workflows/<file>/runs?per_page=30")["workflow_runs"]
after = [r for r in runs if r["created_at"] > cut]
print(sum(1 for r in after if r["conclusion"] == "success"), "green, artifact unmoved")
```

N >= 2 green runs with an unmoved artifact sha is a defect, not bad luck. Go to the newest green run's log
and grep the commit step for its refusal string (`Stale`, `blocked`, `skipped`, `nothing to commit`).

Do not accept a fix from a single green run: the same commit step can be green for the *refusal* path and
for the *success* path, so the log line is the discriminator, not the conclusion field.

## Budgets, retries, and what "over budget" means

A step declaring `MAX_TOTAL_SECONDS` (or similar) may legitimately exceed it. Read where the budget is
checked:

- checked **before each retry attempt** → one attempt may still add its own `fetch` + `pull` + `push`, each
  capped separately, so a step starting just under budget can run to roughly budget + sum(per-op caps).
  That is design, not a hang.
- checked inside every loop iteration and passed to the sleep → tight bound.

Before calling a step wedged, read its own declared envelope and the script's check placement, and compare the
elapsed time against the *script's* worst case rather than against a remembered "normal" duration from an
older, smaller tree.

## Concurrency context: measure commits, not runs

A shared `safe_commit_push.sh`-style helper exists because many writers race for one branch. To size that
race, measure the branch itself:

```python
c = gh("commits?per_page=40")
ts = [parse(x["commit"]["committer"]["date"]) for x in c]
gaps = [(ts[i] - ts[i+1]).total_seconds() for i in range(len(ts)-1)]
median(gaps), sum(1 for g in gaps if g < 60), len(gaps)
```

Workflow-run frequency is a different number and is typically an order of magnitude lower than commit
frequency, because one run can commit several times and non-workflow bots commit too. Quoting run frequency as
"push rate" produces a wrong explanation for why a push lost a race.

## When the refusal is correct

A non-canonical artifact *should* be withheld — publishing it is worse than freezing. So do not "fix" the
commit step's refusal branch. The defect is always the missing verdict check that lets the refusal pass
silently. Change the signal, never the safety.
