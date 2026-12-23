# Adding a gate step to a workflow that is already red

The trap: a repo's `gates.yml` already fails on a hard P0 check. You add your new check at the end and
never notice it does not run.

## Rules

1. **GitHub skips every later step once an earlier step fails.** If the fail-closed gate is at step 16 and
your new step is at 18, your check is decorative exactly when it matters. Add `if: always()` to every step
you expect to run on a red build (and to the report-only ones). Verify it by parsing the workflow rather
than eyeballing the YAML:

```python
import yaml
steps = yaml.safe_load(open(".github/workflows/gates.yml"))["jobs"]["gates"]["steps"]
render = next(i for i, s in enumerate(steps) if s.get("name") and "Render-time gate" in s["name"])
mine  = next(i for i, s in enumerate(steps) if s.get("name") == "<your step name>")
assert steps[mine].get("if") == "always()" and render < mine
```

2. **Prove your gate can go red, in CI, not just locally.** Ship a second step that writes a deliberately
bad fixture to a temp dir and asserts the gate exits non-zero, then a good fixture and asserts exit 0. A gate
that has never failed is untested; a gate whose only failure evidence is a local run will drift.

3. **A gate that fires on honest pages gets disabled by whoever hits it.** Before shipping, read every
false positive in full. Two real cases: an attributed figure ("annualised total returns from Yahoo
Finance") and a UI filter label ("Min net CAGR") both look like claims to a regex. Add context suppression
(label/attribution windows) and a separate verdict class (CAVEATED) for pages carrying a global disclaimer,
so a page that argues against its own number passes.

4. **After editing the DATA a gate compares against, re-run the gate — the page side may now be wrong.**
Measured sequence: a render gate demanded a status pill of 92 because the data said 92; setting the pill to 92
turned the gate green; then quarantining four rows changed the data to 91 and the same gate flipped to
"pill says 92, data says 91". Fix the data and the page together, then re-run the gate in the same pass rather
than assuming the first fix still holds.

5. **A green "Deploy Pages" run is not a live page.** The deploy workflow builds from the pushed tree, and it
can succeed while the artifact you expect 404s (build lag, or an earlier failed deploy that never published).
Verify the URL:

```python
urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "hermes"}), timeout=25).status  # 200
```

and check that a string you know is in the new page appears in the fetched bytes. Report the byte count and
the marker, not just "deployed".

6. **Never make a fail-closed gate green by loosening it.** When the honest fix is unavailable (data does not
reconcile, or a forward test has not closed a trade yet), the options are: fix the underlying data, or record
the check as expected-open with the reason and the date. Editing the threshold is invisible in review and
converts a real signal into a permanent yes.
