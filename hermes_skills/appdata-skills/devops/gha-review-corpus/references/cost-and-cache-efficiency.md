# Cache, cost and notification gating

Depth for loop step 6. Read this before proposing a cache change on a busy repo, and before disabling a
notification channel.

## 1. Measure the cache before touching it

```bash
gh api repos/O/R/actions/caches?per_page=100 \
  --jq '{n: .total_count, gb: (([.actions_caches[].size_in_bytes]|add)/1073741824)}'
gh api repos/O/R/actions/caches?per_page=100 \
  --jq '.actions_caches[] | "\(.size_in_bytes/1048576|floor)MB \(.ref) \(.key)"'
```

The ceiling is 10 GB per repo. **A full cache is worse than a cold one**: every miss evicts an entry another
workflow needed, so installs repeat across unrelated jobs and the queue slows down. Confirm utilisation first,
then group by key family and by `ref` — the interesting structure is in the groups, not the total.

Delete with:
```bash
gh api -X DELETE repos/O/R/actions/caches/<id>
```

## 2. Four shapes that make a cache useless

| shape | tell | fix |
|---|---|---|
| **PR-scoped duplication** | same `key` appears on `refs/heads/main` and on several `refs/pull/<n>/merge` refs; PR entries can be GBs | delete the PR-scoped copies (rebuildable), and stop saving from PRs: `cache: ${{ github.ref == 'refs/heads/main' && 'pip' || '' }}` for `setup-python`, or an `if:` on an explicit `actions/cache` step |
| **key contains a per-run value** | `key: …-${{ github.run_id }}` (also `run_number`, `github.sha` on a busy branch) | write-always, restore-never. Use a **time bucket** so refresh is periodic but reuse happens: a step that emits `date -u +%Y-W%V` into `$GITHUB_OUTPUT`, referenced in the key |
| **per-version fragmentation** | many `setup-python-Linux…-python-3.1x.y-pip-*` entries, each hundreds of MB | `setup-python`'s builtin cache keys on the interpreter patch version. Pick one scheme: either accept one entry per matrix leg, or drop the builtin cache and use one `actions/cache` keyed on a single lock file with `restore-keys`. Never run both for the same dependency set |
| **no cache on an expensive install** | `pip install torch --index-url …/whl/cpu` (or any custom-index wheel) in a workflow whose `setup-python` has no `cache:` | add `actions/cache` over `~/.cache/pip`, keyed on the package spec + interpreter, with a `-v1` suffix to bump when the install line changes |

A repo can hold all four at once. Fix the ones that **cannot hit** first — they cost the most and need no
trade-off — then consolidate schemes.

## 3. Cost signals from a log sweep are log-line counts, not operations

A sweep reporting `install: 139` counted 139 log lines matching `/install/`; the same workflow had **14**
`pip install` commands and a working pip cache. Before converting any cost signal into a change:

1. grep the workflow for the construct (`pip install`, `curl`, `sleep`, `timeout-minutes`);
2. confirm whether the mitigation already exists (a cache step, a timeout, a concurrency group);
3. only then decide.

State the distinction in the report: "139 install *lines*, 14 install *commands*, cache enabled" is a
different finding from "139 installs".

## 4. Where minutes in a long job actually go

- **Timeout hits are usually network waits** inside `timeout-minutes` caps, not compute. Check the step's HTTP
  call count before raising the cap — raising it converts a failure into a slower failure.
- **A multi-thousand-line workflow with 3+ jobs is a sharding problem.** Split by asset class / symbol group so
  the wall-clock per job drops and one slow class stops blocking the rest. Caching does not fix this.
- **Per-symbol download loops** (thousands of downloads per run) want a bulk endpoint; batching changes the
  data shape, so check the consumer before editing.

## 5. Disabling a notification channel without disabling the work

Senders almost always short-circuit on an empty webhook (`if not WEBHOOK_URL: return`), so the switch belongs on
the **secret value**:

```yaml
env:
  DISCORD_WEBHOOK_URL: ${{ vars.DISCORD_ENABLED == 'true' && secrets.DISCORD_WEBHOOK_URL || '' }}
```

With the repo variable absent or `false`, every sender sees an empty URL and returns; scanners, collectors and
backtests run unchanged. Re-enabling is creating the variable with value `true` — no code change, no secret
handling.

**Do not gate the step.** Notification env vars sit inside data steps too (`Run … Scanner`, `Aggregate signals`,
`Run live predictor`), so an `if:` on any step whose body mentions the channel will disable data work. This was
tried and reverted: 22 inserted gates landed on data steps because the matcher looked for the channel name in
the step body. Before committing such a change, print the diff with context and read **which step name** each
inserted line follows; revert the whole tree (`git checkout -- .github/workflows`) if any gate landed on a
data step, then apply the value-gating form instead.

Validation for the value form: every edited file re-parses, `jobs` is a populated dict, no duplicate top-level
keys, and zero ungated `<CHANNEL>_*: ${{ secrets.… }}` lines remain. Check for a second webhook family
(`SLACK_WEBHOOK`) separately and leave it unless the operator asked for it.

## 6. Proving the change

- **Cache change:** the next run's log must show a restore (`Cache restored from key: …`), not merely a green
  conclusion. A cache that saves but never restores looks identical to a working one on the badge.
- **A restore miss can make a green run exercise a smaller pipeline than its name claims.** The log prints `Cache not found for input keys: <key>, <restore-prefix>` and then takes a bootstrap/fallback branch (e.g. `Fewer than 10 models - training a small documented subset ...`). Confirm with `gh api repos/O/R/actions/caches?per_page=100` that no entry matches the prefix, and read the artifact: a run that trained a fallback subset and produced `Generated: 0 predictions` / `active_picks.json: 0` while concluding success is `SILENT_FAILURE` (empty producer), not GREEN. A key containing `${{ github.run_id }}` with `restore-keys: <prefix>-` only hits if some cache with that prefix still exists.
- **Notification change:** the data step still runs to completion and the notify step is skipped — read both in
  one log.
- **Sharding/timeout change:** compare per-job wall-clock before and after on the same workload.
