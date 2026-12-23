# JSON-embedded data widgets — pitfalls

For self-contained HTML widgets (Hermes `::preview`) that embed a dataset in a `<script type="application/json">` element:

- **Serialize params/config to STRINGS in the JSON payload before injecting.** A raw dict (e.g. `{"L": 252, "mode": "LO"}`) breaks JS calls like `s.variant.replace(...)` and aborts rendering at the first row — the page loads with 0 rows and no error visible. Keep the string form consistently through every build step.
- Build the HTML from Python with `json.dumps(data, separators=(",", ":"))` injected through a placeholder; ensure the payload contains no stray `</script>` sequence.
- **pandas/numpy gotchas that abort pipeline builds:**
  - boolean-mask assignment on a DatetimeIndex vs RangeIndex misaligns — use `.values` masks, or assign via `.iloc`/positional arrays;
  - a `.values` view from a masked/derived frame is read-only — allocate `np.zeros(len(idx))`, fill, then wrap in a Series;
  - `itertuples()` yields namedtuples — use attribute access (`row.symbol`), not `row["symbol"]`;
  - Python Windows paths inside f-strings raise `SyntaxError: (unicode error) ... truncated \UXXXXXXXX escape` — use forward slashes or raw strings.
- **Verify interactivity in the browser, not file presence**: load via `file://`, assert summary row counts, click a row, assert the detail/pagination DOM updates. A page with 0 rendered rows means the first JS statement threw — surface exceptions explicitly (`window.onerror` or a try/catch probe) rather than assuming the file is fine.
