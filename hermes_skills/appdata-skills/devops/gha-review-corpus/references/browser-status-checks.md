# Browser-based GitHub status checks

Use the `browser_exec` tool to check GitHub Actions and PR status when the `gh` CLI is
unavailable, unauthenticated, or when the user asks to "check in browser." This is a
fallback verification path — prefer `gh run list` / `gh pr view` when available.

## Navigation pattern

```python
# Navigate (goto_url is more reliable than new_tab)
goto_url("https://github.com/OWNER/REPO/actions")
wait_for_load()
# Extract content via JS
content = js("document.body.innerText")
```

## Pitfalls

- **`new_tab(url)` returns a hash, not a navigation confirmation.** The page may be
  `about:blank` after `new_tab` returns. Use `goto_url(url)` instead — it actually
  navigates the current tab. If you must use `new_tab`, follow with `goto_url` to
  ensure the page actually loaded.
- **The browser session can go to `about:blank` between calls.** If `page_info()`
  shows `url: 'about:blank'`, re-navigate with `goto_url(url)` before extracting
  content. This happens when the session times out or the page is unloaded.
- **GitHub pages load content dynamically.** `wait_for_load()` is necessary after
  navigation, but table content may not be immediately available. If the first
  `js("document.body.innerText")` returns minimal content (just the nav bar), wait
  another moment and re-extract.
- **Extract via `document.body.innerText` split by lines.** This gives the full
  visible text including dynamically loaded content. Filter for relevant keywords
  (workflow names, status words, PR numbers) rather than parsing HTML structure.
- **Import errors from `browser_exec_helpers` are a sign the helper is not pre-loaded.**
  The `browser_exec` tool auto-imports helpers like `new_tab`, `goto_url`, `wait_for_load`,
  `page_info`, `js`, `fill_input`, `click_at_xy`, `capture_screenshot`, `cdp`,
  `ensure_real_tab`. Do NOT import them manually — just call them directly. If an import
  error appears, the call is being routed through a different execution path; retry with
  a bare call to the helper name.

## What to check

### Actions page (`/actions`)
- In-progress runs (workflow name, event, status)
- Recently completed runs (success/failure/cancelled)
- Any red runs with their workflow names

### PRs page (`/pulls`)
- Open PR count
- Specific PR status (merged, open, closed)
- PR checks (passed/failed/queued)

### Individual PR (`/pull/N`)
- Merge status and commit count
- Files changed and diff size
- Checks status
- Conversation (review comments, re-run proofs)

## When to use browser vs CLI

| Situation | Use |
|---|---|
| `gh` CLI available and authenticated | `gh` CLI (faster, structured JSON) |
| `gh` CLI not available or unauthenticated | `browser_exec` |
| User asks to "check in browser" | `browser_exec` |
| Need to see visual layout (annotations, check badges) | `browser_exec` |
| Bulk status check (many workflows) | `gh` CLI (browser is too slow) |
| Checking PR merge state after a peer merge | `browser_exec` (the PR page shows the merge commit, branch, and check results in one view) |
