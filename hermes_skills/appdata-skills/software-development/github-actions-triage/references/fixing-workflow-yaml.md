# Fixing workflow YAML files: retry logic and fail-loud steps

Workflow YAML files themselves are a common source of silent failure. Two patterns account for most of them:

## Steps masked by `continue-on-error: true`

A step with `continue-on-error: true` always reports `success` to the workflow even when its last command exits non-zero. The surrounding job stays green while the actual work never happened. This is the single most common source of SILENT_FAILURE in scheduled workflows.

**Fix:**
- Find every `continue-on-error: true` in `.github/workflows/`:
  `grep -rn "continue-on-error: true" .github/workflows/`
- For each one, decide: is the step genuinely optional (its failure truly does not matter)? If yes, keep it but add a `|| echo` annotation so the failure is visible in the log. If no, remove `continue-on-error: true` so the failure fails the step and the job.
- Never remove `continue-on-error` from a step that is genuinely optional and whose failure should not stop the job — that changes behavior, not just visibility.

## FTP/network steps without retry logic

Network steps (FTP, curl, pip install) that run once and exit on the first transient failure produce red runs that would have passed on retry. Add retry logic with exponential backoff:

```python
MAX_RETRIES = 3
BACKOFF = 10
for attempt in range(1, MAX_RETRIES + 1):
    try:
        <do the work>
        sys.exit(0)
    except Exception as e:
        if attempt < MAX_RETRIES:
            print(f"  Retrying in {BACKOFF}s...")
            time.sleep(BACKOFF)
        else:
            print(f"  FTP failed after {MAX_RETRIES} attempts")
            sys.exit(1)
```

## Unpinned pip packages

`pip install package` without a version pin installs whatever is latest on PyPI, which can break between runs. Pin exact versions:
`pip install "package==1.2.3"` instead of `pip install package`.

## Verify every edit

After editing any `.yml`:
- `python -c "import yaml; yaml.safe_load(open('.github/workflows/<file>.yml'))"` — must not raise
- `bash -n <extracted run block>` — shell syntax must be clean
- Push on a feature branch, then check CI on `main`; a green badge on a PR branch is not proof for `main`.

## See also

- `MAINTENANCE.md` in the same directory for the monthly quota-budget checklist.
- `schedule-run-qa-and-push-budget.md` for the push-budget helper pattern used to prevent retry loops from burning job caps.