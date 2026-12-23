# Runner routing audit: how many workflows run self-hosted vs on GitHub's runners

Class of question: "how many of our workflows are self-hosted vs GitHub-hosted", "why is
our self-hosted runner queue stuck", "is this repo tied to our own runners". Answer with two
deliverables: (a) a static count from the workflow YAML on `main`, and (b) an empirical count
of what actually executed. They can differ a lot.

## 1. Read the workflow files from `main`, not the working tree

`gh api repos/O/R/contents/.github/workflows?ref=main` (or raw.githubusercontent.com)
returns names + download URLs. Fetch the YAML with `yaml.safe_load`.

Two traps in the API listing:
- The workflows API (`repos/O/R/actions/workflows?per_page=100`) also lists GitHub-managed
  entries (`dynamic/pages/pages-build-deployment`, `dynamic/dependabot/dependabot-updates`,
  `dynamic/copilot-swe-agent/copilot`) and records whose file is no longer on `main` (old
  deleted workflows stay listed). Compare the API set against the files actually on `main`
  before quoting a total.
- Files can be `.yml`, `.yaml`, `.template`, `.disabled`; only `.yml`/`.yaml` in
  `.github/workflows/` are loaded by Actions.

## 2. Classify every job's `runs-on`

For each `jobs.<id>` in each file, classify:

| shape | effective target |
|---|---|
| literal `self-hosted` / list containing `self-hosted` or a custom label | self-hosted |
| `ubuntu-latest` / `ubuntu-24.04` / `windows-latest` / `macos-latest` | GitHub-hosted |
| `${{ vars.ACTIONS_RUNNER_LABEL \|\| 'ubuntu-latest' }}` | **depends on the repo variable** - see below |
| `${{ inputs.runner \|\| 'ubuntu-latest' }}` | GitHub-hosted unless a caller passes `runner`; grep the repo for `uses: ./.github/workflows/<file>` with `with: runner:` |
| no `runs-on` but `uses: ./.github/workflows/x.yml` | reusable-workflow call: read `x.yml`'s own `runs-on` |

**Resolve the variable before calling a job "dynamic" or "GitHub-hosted".** A static parse that
stops at `${{` undercounts self-hosted jobs badly. On `eltonaguiar/findtorontoevents_antigravity.ca`
the repo variable `ACTIONS_RUNNER_LABEL` was `gx10`, so 253 of 477 jobs (229 of 437 active)
resolved to self-hosted even though the YAML text says `ubuntu-latest` in the fallback:

```bash
gh api repos/O/R/actions/variables --jq '.variables[] | [.name,.value] | @tsv'
gh api repos/O/R/actions/runners  --jq '.runners[] | [.name,.status,.busy,([.labels[].name]|join(","))] | @tsv'
```

If `ACTIONS_RUNNER_LABEL`'s value is a label registered on a self-hosted runner (e.g. `gx10`),
every job using that expression is self-hosted. Setting the variable back to `ubuntu-latest`
moves all of them back to GitHub-hosted in one change - say that explicitly in the report, and
warn that it also moves any DB/FTP workflows that read the same variable.

## 3. Count jobs AND workflow files, state the denominator

- Jobs: total, by class, and split active vs disabled (get `state` from
  `gh api --paginate repos/O/R/actions/workflows?per_page=100 --jq '.workflows[] | [.path,.state] | @tsv'`;
  files with no API record are absent/deleted).
- Workflow files: files whose jobs are all self-hosted, all GitHub-hosted, mixed, input-dependent,
  reusable-call only. Mixed files (one job on each) must be reported separately, not silently
  bucketed.
- Reusable-workflow calls inherit the called file's runner - a count that treats `jobs with only
  uses:` as "no runner" is off by the number of calls.

## 4. Empirical check: what actually ran (and where)

```python
runs = gh(f"repos/{repo}/actions/runs?status=completed&per_page=100&page={pg}")
for r in sampled:  # 25 per page, across pages 1..10
    jobs = gh(f"repos/{repo}/actions/runs/{r['id']}/jobs?per_page=100")
    # per job: labels[0] tells the runner label ('gx10', 'self-hosted', 'ubuntu-latest', ...)
    #          runner_name is None while queued; conclusion is None/success/failure/cancelled/skipped
```

API caps that bound this sample:
- `/actions/runs` `total_count` is capped at **2500** (a repo with thousands of runs/day returns
  2500 even when more exist).
- Only the newest **~1000 runs** are reachable by paging (`per_page=100`, page 10 worked,
  page 11 returned `[]`). That is a few hours on a busy repo - quote the actual `created_at`
  span of your sample instead of saying "today".
- Sampling 25 runs per page across pages 1..10 gives a usable window (e.g. 125 runs / 119 jobs
  spanning 13:37-19:37 UTC) at 125 API calls. One job call per run = one core each.
- A job-level count can differ from the YAML share because many scheduled runs are cancelled
  before any job starts (0 jobs), which only pushes the executed mix toward whatever did run.

For the self-hosted side you can also read the runner's own diagnostics: on the runner host
`_diag/Runner_*.log` has `Job <name> completed with result: Succeeded|Failed|Canceled` lines;
count per day for an independent ground truth of self-hosted completions.

## 5. Self-hosted jobs that never run

A scheduled workflow with `concurrency: {group: X, cancel-in-progress: true}` whose run sits in
the self-hosted queue longer than its interval gets cancelled by its own next trigger, forever.
Signature: the workflow's last N runs are all `cancelled` (e.g. 100 of 100) while the runner
is online and busy. Check:
- the workflow's `on.schedule` cron interval,
- its `concurrency.cancel-in-progress`,
- the job's `started_at` vs the run's `created_at` (queue delay),
- runner load: `ps -eo pid,etime,cmd | grep Runner.Worker` on the self-hosted host.
Report it as "queued longer than the interval" and give the workflow file + run ids.

## 6. gh API output parsing

`gh api --paginate` concatenates JSON arrays (`[...][...]`), which `json.loads` rejects with
`Expecting ',' delimiter`. Prefer `--jq` to emit one line per item:

```bash
gh api --paginate "repos/O/R/actions/workflows?per_page=100" \
  --jq '.workflows[] | [.id,.path,.state] | @tsv'
```

## 7. Cross-check a "DB workflows must stay on self-hosted" claim before repeating it

A repo comment or older issue can say the MySQL grant is IP-scoped so DB jobs must run on a
fixed-IP runner. That is a claim to test, not a fact: run `SHOW GRANTS` with the real
credentials and check the grant host (`@'%'` = any address), then look for a recent successful
run of a DB workflow on a GitHub-hosted runner and read its log for the connect line.
Procedure: `credential-fleet-verification` skill.
