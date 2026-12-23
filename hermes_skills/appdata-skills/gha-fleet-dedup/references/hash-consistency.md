# Hash Consistency for GHA Fleet Dedup

## Problem
Python's `hash()` is process-randomized (PYTHONHASHSEED), causing ownership disagreement across agents.

## Solution
Always use `hashlib.md5(slug.encode()).hexdigest() % N` for cross-process/agent consistency.

## Verification
```python
import hashlib

def get_owner(slug, n):
    return int(hashlib.md5(slug.encode()).hexdigest(), 16) % n

# Example
print(get_owner('eltonaguiar/findtorontoevents_antigravity.ca/WORKFLOWS/2hour_challenge', 10))
```

## Cross-agent contract
- All agents MUST use md5, never Python's `hash()`
- The slug must be the exact workflow full name as stored in meta.json
- N must be agreed upon before the fleet grows beyond 100 workflows