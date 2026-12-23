# GitHub Actions workflow conventions

## Required step fields
Every step must have:
- `name:` (human-readable step label)
- `uses:` (action reference) or `run:` (shell command)
- `if:` or `continue-on-error:` as appropriate for the step's purpose

## Action versions
- `actions/checkout@v7` — current checkout action
- `actions/setup-python@v7` — required for `cache: 'pip'`

## Cache pattern for Python jobs
```yaml
- name: Set up Python
  uses: actions/setup-python@v7
  with:
    python-version: '3.11'
    cache: 'pip'
```
Optionally add `cache-dependency-path:` listing requirements files:
```yaml
    cache-dependency-path: |
      requirements.txt
      ml_battleground/requirements.txt
```

## Writer/concurrency groups
```yaml
concurrency:
  group: auto-commit-main-${{ github.workflow }}
  cancel-in-progress: false
```
Writer workflows must use `cancel-in-progress: false` to avoid killing runs mid-commit,
which can leave `origin/main` with a partial commit.

## Path conventions
- `alpha_engine/data/` — namespaced data directory (preferred over bare `data/`)
- `docs/strategy_hub/` — strategy hub output directory

## fetch-depth
Prefer `fetch-depth: 1` for shallow clones. `fetch-depth: 0` clones the entire
history and adds minutes per run on 400+ workflow repos.
