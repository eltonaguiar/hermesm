# Is a pip cache actually saving anything?

Caching is not free. Measure the instal step and the cache overhead before adding or keeping a cache step.

## Measured constants (GitHub-hosted runners, this repo)

- `actions/cache` restore step: **~3 s**
- its post/save step: **~2–3 s**
- so ~**5–6 s of overhead per run**, on a hit or a miss

## Break-even, from install-step durations

| install time | verdict |
|---|---|
| ≳15 s | clear win, 5–13 s net per run |
| ~10–14 s | roughly break-even |
| ≤9 s | **net loss** — remove it |

Measured examples: a workflow whose `pip install` took 7 s dropped to 4 s after caching, but paid 6 s of overhead → net
−3 s. One at 9 s went to 8 s with 5 s overhead → net −4 s. Meanwhile a workflow installing a scientific stack took **236 s**
per run: that is the population worth caching.

Rule: read the install-step duration from the run's `steps[].started_at/completed_at` **before** deciding, then cache only
what clears ~12 s. Do not batch-add caches across dozens of workflows on the assumption that caching helps — it inverts
for small installs, and reverting later is its own work.

## The key is shared across workflows

With

```yaml
key: pip-${{ runner.os }}-${{ hashFiles('**/requirements*.txt') }}-wheel-v1
```

every workflow hashing the same requirements files reads **one** wheel cache. Consequences:

- the first adopter populates it; later adopters hit on their **first** run;
- a "cold miss" therefore only means nothing had populated the key yet — it is not evidence the cache is broken;
- a workflow that has its own `cache: 'pip'` on `setup-python` may be restoring *setup-python's* cache, not yours. Read
  the restored key name before crediting the right mechanism.

## `cache: 'pip'` is inert for ad-hoc installs

`actions/setup-python`'s `cache: 'pip'` keys off a **dependency file**. A workflow that runs
`pip install requests numpy` with no requirements file has nothing to hash, so setup-python caches nothing and logs
nothing. A file that *contains* `cache: 'pip'` can be completely uncached. Detect this by grepping the log for
`Cache restored from key` / `Cache not found for input keys` — zero of both means the cache never engaged.

An explicit `actions/cache` on `~/.cache/pip` works without a dependency file (constant key per OS), which is what
makes it usable for ad-hoc installers.

## Claim discipline

"Cache configured" and "cache hits" and "cache saves N seconds" are three different claims. Only the third justifies
the change, and it needs a before/after install-step duration from real runs.
