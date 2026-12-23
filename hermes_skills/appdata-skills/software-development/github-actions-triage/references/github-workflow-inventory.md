# GitHub workflow inventory & failing-run flagging

- The TRUE workflow inventory is the git tree: `git ls-tree -r --name-only origin/main | grep -E '^\.github/workflows/'`.
  The Actions "workflows" UI page is partial — it shows only a visible subset (paginated/hidden) and must NOT
  be treated as the complete list.
- Verify a failing run on its run page: read Status / Conclusion / the annotations block, and separate real
  errors from advisory warnings (e.g. the Node 20 deprecation banner on checkout/setup-python is noise).
- Collect the failure set split by event type (schedule vs workflow_dispatch) AND branch (main vs gh-pages);
  a failure mode often lives in exactly one cell of that grid.
- When the user asks to flag failures to COMS for a second look: publish a retained note with run ids, commit
  shas, and the failing job/step line, plus a pointer on mentions/all + seat inbox; keep investigating in
  parallel and update the same note topic when root causes firm up.
- Watch for early-fail pipeline claims (e.g. "trained 0 models — failing critical train path"): confirm the
  literal log line before reporting, and treat the message as the symptom, not the root cause.
