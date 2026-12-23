# Coverage inventories: the standard, the suites, and the exemptions

A coverage inventory answers "which cases does each suite actually implement?". It is worth having only when it can
fail, because the failure mode of a coverage table is a confident 100% that nobody can contradict.

## Shape

1. **One importable list of cases.** `tools/recorder_standard.py`-style module (or JSON) holding stable ids plus a
   one-line description each. The skill/docs prose points at it; it never restates the ids. Two copies of a case list
   with nothing comparing them is the same defect as two copies of any other record.
2. **Each suite declares what it implements**, e.g. module-level `CASES_IMPLEMENTED = ("scope", "idempotence", ...)`. A
   declaration is data, so the checker can read it without running the suite.
3. **A checker** imports the standard and every declaration (never executing the suites) and prints a per-case matrix.
   It fails on: a case in the standard covered by no suite; a suite declaring an id the standard does not define
   (that is how renames drift); and a pair that is neither covered nor exempted.
4. **Exemptions are first-class rows**, not silence. `EXEMPTIONS[(case, suite)] = {"kind": "exempt"|"external", ...}`
   with:
   - `condition`: the code fact that makes the case inapplicable ("this recorder selects among no candidates, so there
     is no refusal path");
   - `covered_by`: for `external`, the check that does cover it;
   - the date it was written, so it can age out.
5. **Self-test the checker itself** by planting both failures (add an unimplemented case to the standard; add an
   undefined id to a declaration; delete an exemption) and requiring a non-zero exit with the specific message, then
   restoring both files byte for byte.

## The rule the matrix cannot enforce

**Declaring a case is not implementing it.** Writing `CASES_IMPLEMENTED = (..., "duplication", ...)` because the tool
*should* detect duplicates, when its validator has no duplicate check at all, produces a matrix that reads 16 of 16 and
is wrong in the one direction that matters — reassuring. The order that cannot lie:

1. write or find the defect the case names, confirm the tool currently misses it;
2. add the detection and a suite assertion that fails without it;
3. only then add the id to the declaration, and add a mutation case that removes the detection so the assertion is proven
   able to fail.

An exemption carries the same hazard one step out: "this does not apply here" is a claim about code that stops being
false the moment someone adds the capability. Give each exemption the assertion it depends on and a review clock; a check
that re-evaluates the condition is better than one that only counts the exemption as covered.

## Matrix output that is worth reading

```
recorder coverage: 8 case(s), 13 covered + 3 exempted of 16 pairs, 0 problem(s)
  scope              five-survivor=yes       hrv=yes
  duplication        five-survivor=yes       hrv=yes
  refusal_reported   five-survivor=yes       hrv=exempt
  lost_source        five-survivor=exempt    hrv=yes
  stale_source       five-survivor=external  hrv=yes
```

Three distinct marks (covered / exempt / external) and a denominator on the summary line. `NO` never appears in a
passing run: a pair is covered, exempted with a reason, or the run is red.
