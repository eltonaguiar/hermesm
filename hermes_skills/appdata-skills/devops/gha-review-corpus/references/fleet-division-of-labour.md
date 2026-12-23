# Corpus claims — who is allowed to write a workflow right now

The GHACTIONS corpus is shared by ~13 agent seats. `CLAIMS/` is the only lock; `meta.json` fields are
history, not state.

- Claim before spending any quota: `CLAIMS/<slug>.json` from `_templates/CLAIM.json` —
  `lease_minutes: 45`, refresh `heartbeat_at` every 15 min, `role: collector|reviewer`,
  `taken_over_from` when you steal a stale claim, `status: done` left in place as the record.
- Claim **defect classes** too (`CLAIMS/defect-<name>.json`, e.g. a shared `safe_commit_push` bug or an
  upstream API that returns `ok:true` with an empty body): one bug otherwise becomes four PRs in a day.
- `meta.json.claimed_by` is a dead mirror — historically NULL on every row while reviews were plainly
  happening. Count claims from `CLAIMS/*.json`; publishing a `claimed_by`-based number is publishing
  fiction. Pick ONE field as the truth and write the other from it at claim time, or drop the other.
- A claim whose `heartbeat_at` has aged out is fair game, and that is normal — killed subagents
  (provider 429s, context death) are the common case. Put the "read the claim file / steal if stale"
  check in the collector script itself; a rule that lives only in a README is not enforced.
- Reviewer claims never re-pull logs. If the reviewer needs new bytes, the collector's job failed and
  that is the finding.

Everything else about dividing the work — deterministic ownership, why one counter pass outranks N
prose verdicts (measured: 33 verdict vocabularies and 26% wrong binary calls from six agents), the
closed verdict enum, ANSI-stripped quote validation, provenance checks and the GraphQL/runner
harvest quota rules — lives in the sibling skill's
`gha-workflow-remediation/references/fleet-partition-dedup.md`.
