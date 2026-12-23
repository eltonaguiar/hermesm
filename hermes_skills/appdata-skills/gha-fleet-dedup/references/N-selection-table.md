# N-Selection Table for GHA Fleet Dedup

## Recommended N values

| Fleet Size | Agent Count | Recommended N |
|------------|-------------|---------------|
| 100-200    | 2-5         | 10            |
| 200-500    | 3-8         | 15            |
| 500+       | 5-12        | 20            |

## Selection rule

- Choose N such that `fleet_size / N >= 10` (at least 10 workflows per agent)
- Minimum N = 5 to avoid severe imbalance
- Rebalance when fleet changes by >20% quarterly