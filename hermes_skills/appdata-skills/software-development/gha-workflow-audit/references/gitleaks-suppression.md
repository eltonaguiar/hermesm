# Gitleaks: what actually suppresses a finding (measured, gitleaks 8.24.3)

Four approaches failed on the same line (`key: pip-walk-forward-py311-v1`, flagged by
`generic-api-key`, entropy 3.703465):

| attempt | result |
|---|---|
| inline `#gitleaks:allow` on the finding line | FAILURE (run 48529663044) |
| top-level `[[allowlists]]`, `regexTarget = "line"` | FAILURE (run 48530985915) |
| top-level `[[allowlists]]`, secret-target, unanchored regex | FAILURE (run 48533337766) |
| top-level `[[allowlists]]`, secret-target, **exact literal value** | FAILURE (run 48534272128) |

If an allowlist containing the exact captured value does not suppress, the regex is not the
problem: in that setup the top-level `[[allowlists]]` did not apply to findings from the extended
default ruleset (`[extend] useDefault = true`). Treat any `.gitleaks.toml` suppression entry as
unverified until a scan proves it — and never tell a PR owner to add one as if it were known to work.

## Scanning is history-based

`gitleaks detect --log-opts="--no-merges --first-parent"` runs `git log -p SHA^..SHA`. A finding in
an **earlier commit** of a PR is re-detected even after the line is edited or deleted in a later
commit. Editing HEAD cannot clear it.

Real unblocks, in order of cleanliness:
1. drop the offending commit from history (squash / recreate the branch) — **this is the one that
   actually lands in practice**: a PR blocked on this went green and merged as soon as its branch was
   recreated as a single squashed commit, with no config change at all;
2. `--baseline-path` in the scan workflow to accept known findings;
3. only then, config-level suppression — and verify it with a real scan before recommending it.

## Verifying a config fix: `gh run rerun` cannot show it

`gh run rerun <id>` re-executes the **same** run at the **same** merge ref, so a change to `.gitleaks.toml`
landed on `main` afterwards is not picked up and the run fails identically — which reads as "the config fix
did not work". It did not get tested.

To verify a scan-config change, force a new evaluation of a merge ref that includes `main`:

- push a commit to the test/PR branch (an empty commit is enough) — a `pull_request` run checks out
  `base(main) + head`, so main's new config applies without touching the contributor's file; or
- dispatch the scan workflow on a ref that already carries the change.

State which run proved it, because "merged" is not "verified" for this class.

## Identify the captured secret before writing a regex

Compute Shannon entropy of the candidate string and compare with the entropy gitleaks prints.
A match to several decimal places names the exact secret, which rules out "the captured value is
a fragment including surrounding text". Python:

```python
import math, collections
def shannon(s):
    c = collections.Counter(s); n = len(s)
    return -sum((v / n) * math.log2(v / n) for v in c.values())
```

A bare string with no `key:`/`token:` context usually does NOT trigger `generic-api-key`, so a
canary built that way proves nothing about allowlists — it passes because nothing matched.
