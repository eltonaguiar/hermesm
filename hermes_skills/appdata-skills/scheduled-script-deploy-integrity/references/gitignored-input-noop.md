# A gitignored input makes a scheduled job a guaranteed no-op

The failure shape: every scheduled tick is green, the log shows `could not load/open <path>`, and the job
does nothing at all. It is not intermittent, not a network problem, and not visible in any "did the job
fail?" check — the input is **gitignored**, so a fresh checkout never contains it and the loader's
empty/default branch runs on every single tick.

## Detect it in three commands

```bash
git ls-files --error-unmatch <path>      # rc 1  -> never committed
git check-ignore -v <path>               # <file>:<line>:<pattern>  -> deliberately ignored
rm <path> && <entrypoint>                # exit 0 + "empty" log line -> the defect
```

Then confirm what the green run actually did: no rows written, no rows changed, no trade, no message.
Also check the filter behind the loader — a job can load a real payload and still emit nothing because its
thresholds are unreachable. Quote the payload's own maximum against the threshold and report that as a
separate strategy question; do not let it hide the plumbing bug or be "fixed" silently.

## Fix pattern — two halves, both required

1. **Gate step before the producer**: fetch or generate the input, validate its shape, and let the failing
   command fail the run. Do not copy the neighbouring jobs' `curl … || echo "::warning::…"` habit — a
   warning preserves the silent no-op exactly.

```yaml
      - name: Fetch dashboard payload
        run: |
          set -euo pipefail
          mkdir -p audit_trail/data
          curl -fsS --retry 3 --retry-delay 5 --max-time 180 \
            "https://<host>/audit/data/dashboard_payload.json" \
            -o audit_trail/data/dashboard_payload.json
          python3 - <<'PY'
          import json
          doc = json.load(open("audit_trail/data/dashboard_payload.json"))
          picks = doc.get("picks") if isinstance(doc, dict) else None
          if not isinstance(picks, dict):
              raise SystemExit("::error::dashboard_payload.json has no picks object")
          print("dashboard_payload.json: %d active picks" % len(picks.get("active") or []))
          PY
```

   A heredoc works inside a YAML `|` block because the block indentation is stripped — keep the body and
   the terminator at the same indent as the rest of the script.

2. **Producer fails loud**: replace `if not payload: print(...); return []` with a raised error carrying
   `::error::` and where to obtain the file. Keep a genuinely empty input a success — "no rows today" is
   data, "no file" is broken plumbing. State that distinction in the comment so nobody reverts it.

## Verify the step itself, and quote exit codes

Extract the real `run:` block with `yaml.safe_load`, write it to a `.sh`, run it in the scratch clone (this
catches indent/heredoc bugs a parse check accepts), then run the negative controls:

- positive: bytes fetched and rows parsed (`38,782,337 bytes`, `18 active picks`);
- producer with the input deleted → non-zero + the `::error::` line;
- producer with an empty-but-valid input → exit 0 (the loud path did not swallow real data);
- fetch URL swapped for a 404 → `curl` rc 22, step fails;
- payload present but missing the key → rc 1 with the annotation.
