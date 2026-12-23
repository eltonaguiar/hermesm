# Undefined `${{ secrets.X }}` is a silent empty string

A workflow that references a secret name that does not exist does **not** fail. The lookup
evaluates to `""`, the step runs with an empty env var, and nothing in the log says so
unless the code checks. Cheapest to find by inventory, not by reading logs.

## Audit

```python
pat = re.compile(r"\$\{\{\s*secrets\.([A-Za-z_][A-Za-z0-9_]*)\s*\}\}")
# enumerate .github/workflows/*.yml blobs from origin/main, never the working tree
# (a checkout can lag main by hours), then:
gh("/repos/{o}/{r}/actions/secrets?per_page=100")   # total_count + names = the store
gh("/orgs/{owner}/actions/secrets")                 # 404 => user-owned repo, no org fallback
gh("/repos/{o}/{r}/environments")                   # then .../environments/<env>/secrets
```

Exclude `GITHUB_TOKEN` (injected by the runner). Report as "N of M distinct names,
K reference sites" — the site count sizes the work.

## Gotchas

- **`grep -c` over the merged fix counts your own comments.** A comment explaining
  "`secrets.OLD_NAME` does not exist" keeps matching after the fix. Verify by grepping the
  `${{ secrets.X }}` form, or read the lines back, before claiming the old name is gone.
- **The cap is 100 for user-owned repos.** Creating a missing name needs a slot freed by an
  irreversible delete, so renaming to an *existing* secret with the same provider slug is
  usually the fix. `ALPHA_VANTAGE_KEY` -> `ALPHA_VANTAGE_API_KEY` is safe; 
  `CRYPTOSCAN_API_KEY` -> `CRYPTO_SCAN_KEY` is a guess about a different spelling and
  belongs in an issue, not a silent rename.
- **Change only the right-hand side.** `ENV_NAME: ${{ secrets.NEW }}` keeps the env var name
  the script reads: no script edit, no behaviour change beyond the value.
- **Prove resolution from the runtime, not the YAML.** A step that echoes an env var prints
  `NAME:` (empty) before and `NAME: ***` after — `***` is GitHub masking a non-empty value and
  is the strongest cheap proof. Then find the consumer's own line (`WARNING: ... API key not
  provided` vs an API response) to show the code path actually ran.
- Dispatch on the PR branch for that proof before merging; those workflows often commit their
  own artifacts and will push a `chore:` commit onto your branch — force-push back to your own
  commit so the PR stays the files you changed.
