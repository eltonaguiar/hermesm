# Audit delegation routing before a fan-out, not after it fails

A child's model comes from `delegation.backends.model_map` unless the task passes `option`. Two
failures follow from that, both observed on one host:

- **Every child inherits the map default.** With `default: paid` (provider `mercury`, model
  `mercury-3`), a five-task fan-out ran five children on one model; that model rate-limited three
  consecutive attempts and the children died saying "rate-limited every one of N attempts".
- **A stale option id kills the child that picks it.** `fr-step` still pointed at
  `step-3.7-flash`, which the vendor had disabled upstream; the child failed instantly with
  `HTTP 404: Model 'step-3.7-flash' is disabled`. Nothing was wrong with the task text.

Neither shows up until a fan-out runs, and both look like "the fleet is broken".

## Pre-fan-out checklist (30 seconds, saves a whole batch)

```python
import yaml, os
d = yaml.safe_load(open(os.path.join(os.environ["LOCALAPPDATA"], "hermes", "config.yaml"), encoding="utf-8"))
mm = d["delegation"]["backends"]["model_map"]
print("default:", mm["default"], "| options:", len(mm["options"]))
for o in mm["options"]:
    if "step" in str(o.get("model", "")).lower():   # or any family you know is retired
        print(o)
```

1. **Read the default** and resolve it to a concrete provider/model. If it pins one model, expect
   every child without an option to queue behind that model's rate limit.
2. **Prefer a pool/routing option as the default** (`auto:reliable`, `pool-auto`) — no pinned id, so
   the router fails over instead of the child dying on one account.
3. **Grep the option list for retired model families** whenever a child returns 404 "disabled".
   Repoint the option rather than editing the task text; the option is what routed it there.
4. **Pass `option:` per task and use a different option per child.** With pinned options the model is
   provable per child (that is what "ten children on ten distinct models" means); with pool routing
   the child's model is chosen at request time and cannot be attributed after the fact.

## Editing the option map without breaking config

- Back up `config.yaml`, edit, then **re-parse it with `yaml.safe_load` before anything else**. A
  description string containing an unquoted `:` or `>` (e.g. `repointed: stepfun id is disabled`) is
  invalid YAML and takes the whole config down; quote it or drop the colon.
- Confirm the change with `hermes config check` (expect `Config version N ✓`) and by re-reading the
  option you touched.

## The other child-killer: asking a child to read a huge file

Two children died with `HTTP 429: Rate limit reached: input token limit exceeded` on tasks that told
them to audit pages of 156 KB and 612 KB. A child reading a 600 KB HTML file blows its input cap and
the failure surfaces as a rate limit, which sends you debugging the router.

- Never hand a child a page over ~100 KB. Pre-extract the numbers with a script and pass those, or
  tell the child to run a targeted regex and print only matches.
- Same rule for big JSON (a 50 MB hub payload): give the path plus the field names, never the dump.

## Reading a child failure honestly

- `rate-limited every one of N attempts` → the model behind the option is throttled; check the default
  and the option, not the task.
- `404 ... is disabled` → retired model id in the option map.
- `input token limit exceeded` → the child was given too much to read.
- A child that finishes but produces nothing useful usually had no write access to the path it was
  told to edit; give absolute paths and say whether it may commit (default: edit and report, parent
  commits — that keeps one writer per file).
