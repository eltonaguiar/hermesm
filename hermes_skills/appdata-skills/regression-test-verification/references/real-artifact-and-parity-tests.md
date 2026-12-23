# Verifying tests that must read the REAL artifact, and dual-port gate parity

## Real-committed-artifact tests

When a gate/loader has a "real artifact" path (e.g. a PBO CSCV artifact consumed by the gate in
production), a test that only validates a synthetic fixture proves nothing about the path CI ships.
The guard test must point the loader at the committed artifact and assert the artifact's OWN numbers
are read.

- **Pull the exact committed bytes from git history, not from a fixture and not from the working tree.**
  `git show <commit>:<path>` returns the byte-exact blob; install it at the loader's real path inside a
  temp tree. This also keeps the test green when the working tree's copy is quarantined/removed, and it
  pins what was actually staged.
- **Install EVERY companion file the artifact references.** An artifact that names a matrix/together file
  (`matrix.path`) will fail validation unless that file is installed beside it at the same relative
  location. Reading only the artifact JSON and running the loader gives a false "matrix file not found" —
  and a false FAIL — even though the artifact itself is fine.
- **Create the destination directories before writing the installed files.** A fresh tempdir has no
  `docs/` subdir; `open(path, "wb")` raises FileNotFoundError unless the parent dir was made first.
  The classic symptom: the same exact logic passes when executed interactively (where the dir already
  exists) and fails inside the test's tempdir.
- **Assert the artifact's own values surfaced into the gate report**, e.g. `inputs.pbo.valid is True`,
  not merely that the run exited 0 — the gate can evaluate a row against a missing/different artifact and
  still run.
- **Pin the sha256 of the pinned files in the artifact/test documentation** so a future artifact swap
  (rename, deletion, content change) is visible as a clean test failure rather than a silent change.
- **Lifecycle:** commit content may be quarantined in the current tree (a later commit withdrew it).
  Pull from the original staging commit, not from `HEAD`, and note the staging commit in the artifact.

## Dual-port gate param equality (JS/Python)

When one gate is implemented twice — e.g. a browser `hc_filter.js` and a Python port both consuming a
shared `config/hc_gate_params.json` — output-level parity (run both over N picks, diff verdicts) only
catches drift when the payload happens to contain rows that exercise the differing parameter. A payload
without such rows reports `divergent=0` even when the ports disagree.

- **Add a key-by-key equality guard** that evaluates the JS param dict (via the module's exported
  `getHcGateParams()` in Node) and the Python dict (`get_hc_gate_params()`), and asserts every key
  agrees. This fails fast on the first divergence instead of on the next lucky payload.
- **The guard will find its own first divorce.** On first run it typically surfaces one or more keys the
  two ports expose asymmetrically (one port has a default the other only applies via a hardcoded
  fallback that is not a params-dict key). Fix by adding the missing key to the port's embedded defaults
  so both dicts are structurally identical — do not weaken either gate.
- **Pin the exact values that were the subject of drift** (e.g. assert `trustScoreMinOther == 6` on
  both sides) so a future reversion is caught even before a full key diff matters.
- **Compare only the keyspace the shared config does NOT cover.** Both ports merge
  `config/hc_gate_params.json` over their own embedded dict, so a key present in the config is
  overridden on both sides and any embedded disagreement is inert. Diffing the raw embedded dicts
  therefore drowns the one live key in noise (measured: 12 inert value diffs vs 1 live key). Compute
  `live = (keys(js) ^ keys(py)) - keys(config)`, require it empty, and require equal values for the
  keys in it; keep the masked diffs as a printed tally only. Merged-dict comparison (`getParams()` on
  both sides) is equivalent for live drift but says nothing about a key the config may *stop* covering.
- **Config presence is a runtime MODE, so assert the embedded dicts too.** "Embedded diffs are inert"
  holds only while the config actually loads. When it does not — partial/sparse checkout, a browser
  fetch of `config/hc_gate_params.json` failing, a worker image missing `config/` — each port silently
  falls back to its own embedded values and the disagreement becomes the live behaviour. Measured: a
  harness run in a checkout whose sparse set excluded `config/` reported **66 divergent picks of
  3,500** (JS embedded 45/6/0.80 vs Python embedded 50/5/0.90); after `git sparse-checkout add config`
  the same payload reported **0**, with the embedded values untouched. So before interpreting any
  divergence count, assert the config file is readable from the harness's own CWD, and add a second,
  cheap test that parses both **embedded** dicts and requires them equal — it is the only witness for
  the fallback mode, and it needs no payload, no node and no network.
- **Toggle the suspect constant and re-measure before claiming the cause.** A divergence count that
  does not move when you flip the value you blamed means it was not the mechanism: changing
  `confidenceMax` 0.90 -> 0.80 left 66 divergences at 66 on the same payload, while the actual driver
  was three stale embedded keys plus the absent config. Report the two counts as the evidence, not the
  reasoning that suggested the value.
- **A key outside the config is a gate with no witness.** The one key absent from the config
  (`commodityConfidenceMin`) was also the one that drifted and stayed undetected for ~7 months: the
  behavioural parity run kept reporting `divergent=0` because no sample row reached the band. Treat
  "config covers every key" as the invariant to enforce, not a comment to trust — and check each live
  key is actually *read* by the port (declared-but-never-consumed is the same silent no-op).
- **A shallow merge silently deletes whole sub-objects.** `hcMergeShallow(embedded, config)` replaces
  `signalGroups` wholesale, so a group present only in the embedded dict (7 vs config's 6) disappears
  at runtime and its strategies count 0 independent groups. Chained-after fixes do not help; the
  finding is "config and embedded nested objects must have the same shape", quantified against the
  payload (0 of 3,500 picks in that group here) rather than reported as a scare.
- **A pure-Python JS-literal reader removes the node dependency from the guard.** Slice the balanced
  `{...}` after `var HC_GATE_PARAMS_EMBEDDED` (skipping `//` and `/* */` while counting braces — a
  comment containing `}` truncates the literal), strip comments, quote bare keys, swap single for
  double quotes, drop trailing commas, then `json.loads`. Cross-check it once against
  `node -e "require(...).HC_GATE_PARAMS_EMBEDDED"` (41/41 keys byte-identical) and the pytest suite
  runs anywhere, including a runner without node.

## Node-invocation pitfalls

- Node probe for a browser-export file: pass the REPO ROOT as `process.argv[i]` and require
  `path.join(..., 'audit_dashboard', 'hc_filter.js')` — passing the file path itself and appending
  `'..'` double-appends the subdir and fails with "Cannot find module".
- `gh api` has no `-o` flag — download run-log zips with `curl -H "Authorization: token $(gh auth token)"`
  (see the github-actions-log-access skill).
