# `option` placement — per task, not per call

The `option` delegation token belongs **inside each task object** in the
`tasks` array passed to `delegate_task`, not at the `delegate_task` call level.

## Correct

```python
delegate_task(tasks=[
    {"goal": "...", "context": "...", "option": "fr-luna"},
    {"goal": "...", "context": "...", "option": "fr-q37"},
])
```

## Incorrect (silently ignored)

```python
# WRONG: top-level `option` is ignored; all children get the default route
delegate_task(tasks=[...], option="fr-luna")
```

## Symptom

Every child reports the same model despite distinct `option` values in your
dispatch. The top-level parameter is not part of the `delegate_task` schema;
`option` is only read from within each task dict.

## Cross-check

Distinct `option` tokens may resolve to the same underlying model — verify
against `delegation.backends.model_map` after dispatch if model diversity
matters for the task.

## Hard rules (unchanged)

- Every task uses a distinct `option` token.
- Legacy names `fr-ds`, `fr-reliable`, `fr-largectx` are rejected — collapse to
  `auto:reliable`.
- Prefer RUNNER tasks (run a script, paste ≤12 stdout lines) over researcher
  children to avoid 429 fan-out death.
