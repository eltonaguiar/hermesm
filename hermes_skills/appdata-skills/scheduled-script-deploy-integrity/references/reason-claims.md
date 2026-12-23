# Checking that reasons are still true

Depth for `scheduled-script-deploy-integrity`. A recorded reason is a claim about behaviour; the hash check only proves
the file did not change. These are the checks that turn an annotation into evidence.

## Claim classes

| class | how to detect it | assertion | failure means |
|---|---|---|---|
| shim | `kind == "shim"` or "shim" in the reason | every `os.path.join(REPO, "tools", "<name>")` ref resolves to a file | the shim delegates to nothing and exits 0 |
| host path | an absolute path appears in the body | path exists (warn, don't fail, for `E:`/external drives) | the premise "this runs on this host" no longer holds |
| service | reason names an endpoint (`:PORT`, "router") | unauthenticated GET of the exact path it names returns **200** — not `<500`, not "any response" | the tool has been running against a dead or closed endpoint |
| keyless | a line of the body says `keyless` near a local URL | GET that path with NO credential returns 200; 401/403 fails the line by prefix | the claim is stale: the endpoint now requires auth, so this voice has silently stopped contributing |
| ssh target | reason says it operates a remote host | TCP connect with a short timeout | warn only: a sleeping box is not a broken record |

**A lenient liveness probe passes on exactly the wrong endpoint.** `status < 500`, or a helper that tries `/` and
`/v1/models` and returns true on whichever answers, reports health while the API refuses every caller: measured, `/`
served a UI page at 200 and `/v1/models` returned 401, and a planted "keyless" line passed the lenient version. Only
an exact-status, exact-path assertion discriminates reachable from usable. When the claim says keyless, send NO
credential — sending one proves the opposite thing.
| ssh target | reason says it operates a remote host | TCP connect with a short timeout | warn only: a sleeping box is not a broken record |

Exit 9 on any failed claim; print one `FAIL <script>: reason says X, but Y` line per failure so the message names the
reason it breaks, not just the file.

## Coverage of a claim class, not a sample of it

Testing the claims you happened to read is not coverage: six read watchdogs out of fifteen proved whatever was easiest to
open. Enumerate the class over the whole tree and make the gap a number.

1. Detect the class mechanically (a regex for the claim vocabulary: `\bsilent\b`, `\bsilence\b`, `prints? nothing`,
   `empty (stdout|output)`, `speak[s]? only`), never by remembering which scripts looked relevant.
2. A detected script is covered only if its filename appears in the harness that tests it. Anything else must be in a
   baseline file with `{added: <date>, why: <why not yet>}`, and an entry older than N days (14 works) fails the run.
3. A NEW instance with no test fails immediately — that is the whole point: the next script to claim silence should be
   unable to inherit the class's credibility.
4. Report `claims N | tested M | allowlisted K | new-or-expired J` and put the failing names first. The numbers are the
   artifact; "we tested the watchdogs" is not.
5. Allowlist entries need a reason that names the blocker (live broker, gh auth, SSH to a box, UI Automation, another
   repo's git). "Not done yet" is a clock with no content and will be renewed forever.
6. Keep the coverage check out of the pass/fail path of the claim tests: a backlog of untested claims is a finding to
   report, not a reason to stop running the tests that do exist.

**Word-boundary every claim regex.** Matching bare `silent` also matches `silently dropped` and PowerShell's
`SilentlyContinue`: measured, that reported three innocent scripts as watchdogs and cut 22 claims to 15 once fixed. A
coverage check that cries wolf trains its reader to ignore the row, which is worse than no row — the same failure as an
always-red gate.

## Investigation recipe when a service claim fails

1. Probe each declared endpoint directly: connection refused vs 401 vs 404 are three different findings and only the
   first is "the service is down".
2. Probe the model ids / routes the script names — an id that 404s means the script has been failing on every run, not
   intermittently. Distinguish this from a transient 5xx retry.
3. For 401, find the credential the working tools use (this host: `settings.unified_api_key` in the FreeLLMAPI sqlite
   DB, opened read-only) and retry with it. Never inline a key; read it at runtime and print only pass/fail.
4. Prove the fix with live calls through the script's OWN function, not a reimplementation: import the module, call
   its request helper, print status/latency/text for each voice.
5. Update the reason to state the measurement and the correction, with `reason_corrected_utc`, then regenerate twice
   (generate → write reason → generate) so the text is not parked in `superseded_reason`.

A job with N voices where N-1 fail silently is worse than a job that crashes: it keeps producing plausible output with
thinner evidence. That asymmetry is why service claims belong in the check set.

## Detecting absence, not just placeholders

```python
PLACEHOLDERS = ("not yet reviewed", "CHANGED since last generation", "TODO", "tbd")
unreviewed = (not reason.strip()) or reason.startswith(PLACEHOLDERS)
```

Without the empty-string branch the queue silently skips every entry that never had a reason field — the failure mode
is a clean zero that looks like success. Backfill such entries through the generator so they acquire a clock
(`not_reviewed_since`) rather than being fixed in place without one.

## Test matrix

| case | how | expected |
|---|---|---|
| floor passes | run the reason-floor check on a reviewed tree | rc=0, `N of N meet the floor` |
| floor fails | set one reason to `TODO` and clear its owner | rc=9 naming all three problems (length, placeholder, owner) |
| shim claim fails | add a probe shim whose body names `tools/nonexistent_tool.py` | rc=9, message names the missing target |
| service claim fails | point a probe at a dead port | rc=9, message names the port and the error class |
| service claim is too lenient | plant `keyless ... http://127.0.0.1:<port>/v1/models` while that path needs auth | rc=9, `... but HTTP 401 on /v1/models without auth`; delete the probe, rc=0 again |
| empty reason | blank one reason, run the builder | becomes `not yet reviewed: no reason recorded`, with a since date |
| reason survives | write a reason, run the builder twice | reason preserved verbatim, `--check` rc=0 |

Prune probe entries from the canonical afterwards; a re-added probe returns as `CHANGED` and makes the next test read
wrong.
