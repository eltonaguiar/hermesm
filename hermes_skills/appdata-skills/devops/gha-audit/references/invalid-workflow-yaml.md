# Invalid workflow YAML: startup failures and dead lints

Two failure classes that corrupt a census because neither is a product defect, and one of them
produces no log at all.

## 1. `startup_failure` — the workflow never started

| signal | meaning |
|---|---|
| `conclusion: failure` | it is counted as red like any other failure |
| **`jobs: []`** | no job was ever created — there is no step log, no annotation, nothing to read |
| run `name` is the **raw file path** (`.github/workflows/x.yml`) | GitHub could not parse the file, so it had no `name:` to display |

Confirm with the jobs endpoint, never with a log download:

```bash
gh api "repos/{o}/{r}/actions/runs?status=failure&per_page=100" \
  --jq '.workflow_runs[] | select(.name | startswith(".github/workflows/")) \
        | {id, name, event, head_sha, created_at}'
gh api repos/{o}/{r}/actions/runs/{id}/jobs --jq '.jobs | length'   # 0 = never started
```

Typical cause: a **duplicate top-level key**. `PYTHONPATH:` written twice, or two `env:` blocks, is
enough. GitHub rejects duplicate mapping keys outright; PyYAML accepts them (last wins), so a local
parse reports the file as valid.

Locate duplicates without trusting a parser — scan for column-0 keys and count them:

```python
import collections, re
text = open(".github/workflows/x.yml", encoding="utf-8").read()
keys = [l.split(":")[0] for l in text.splitlines() if re.match(r"^[A-Za-z_][\w-]*:", l)]
dupes = [k for k, c in collections.Counter(keys).items() if c > 1]
```

Fetch the file **at the failing run's head_sha**, not at the default branch: the branch that broke may
have been fixed on main while the branch itself still carries the duplicate, and each push re-triggers.

## 2. A lint that exits on its own configuration

`actionlint` exit codes: `0` clean, `1` findings, **`3` the config file could not be parsed**. Exit 3
means **zero workflows were linted**, while the repo shows one red run per trigger — which reads as a
lint finding if you only look at the badge.

```
actionlint: 1.7.7
workflow files matched: 421 (minimum 300)
could not parse config file ".github/actionlint.yaml": yaml: unmarshal errors:
  line 127: mapping key ".github/workflows/a.yml" already defined at line 78
  line 130: mapping key ".github/workflows/b.yml" already defined at line 81
##[error]Process completed with exit code 3.
```

Read three things in that log before concluding anything: the **exit code**, the
**`workflow files matched: N`** line (N > 0 but nothing linted ⇒ the config died), and the **line
numbers** of any duplicate-key error (they decide the next section).

Config schema, for reference: `self-hosted-runner.labels`, `config-variables`, and
`paths.<glob>.ignore`. Duplicates are only fatal in the mapping keys — the `ignore` lists are free-form.

## 3. The duplicate that exists only in the merge tree

A `pull_request` run checks out the **merge of head and base**, so a key added independently on both
sides produces an invalid merged file while each side alone is clean:

| where | state |
|---|---|
| base (main) | N unique entries, no duplicates |
| PR head | clean, and **shorter** than the error's line numbers |
| **merge tree** | **both copies** ⇒ the tool exits on parse |

Decisive check — compare the reported line number against the file's actual length at `head_sha`:

```bash
gh api repos/{o}/{r}/actions/runs/{id} --jq '.event, .head_sha, (.pull_requests[] | .number)'
# then fetch that sha's file and count lines; if the error names line 127 and the file has 126,
# the offending copy is merge-only
```

Consequences worth stating in the report:

- **No branch-local test can catch it.** Neither side contains a duplicate, so a test that runs on the
  branch or on main passes. **Dedupe by agreement, not by deletion:** move the branch's copy to the
  base's own offset with identical text, so the two sides agree line-for-line there and the merge
  yields one definition — or rebase so the branch's diff no longer adds the key at all.
- **Do not delete the entry.** Each side needs it for its *own* tree: a branch whose workflows carry
  the key independently of the base will fail its own parity test with "uses X, not exempted" the
  moment the entry is removed. Deleting looks like a dedupe and is actually a second regression; it
  was caught only by re-checking the entry count before committing.
- **It amplifies.** Every push to that branch and every PR sync re-runs the same doomed parse, so one
  stale copy becomes dozens of red runs across several PRs.
- **Attribute it correctly.** If your own change (e.g. adopting a key that needs a config exemption)
  created the need for those entries, say so — the duplicate is downstream of that, and the branch
  owners will otherwise hunt the wrong file.

## 4. Guard: fail on a repeated mapping key

A test that reads a parsed dict cannot see duplicates. Load the **raw text** with a loader that raises:

```python
def test_config_has_no_duplicate_mapping_keys():
    raw = CONFIG.read_text(encoding="utf-8", errors="replace")

    class _Strict(yaml.SafeLoader):
        pass

    def _reject(loader, node, deep=False):
        seen = {}
        for key_node, _ in node.value:
            key = loader.construct_object(key_node, deep=deep)
            if key in seen:
                raise AssertionError(
                    "duplicate mapping key %r at line %d (first at line %d): PyYAML accepts "
                    "this silently and the linter exits 3 on it"
                    % (key, key_node.start_mark.line + 1, seen[key]))
            seen[key] = key_node.start_mark.line + 1
        return yaml.SafeLoader.construct_mapping(loader, node, deep=deep)

    _Strict.add_constructor(yaml.resolver.BaseResolver.DEFAULT_MAPPING_TAG, _reject)
    yaml.load(raw, Loader=_Strict)
```

**Prove it both ways before landing it.** Positive control: a synthetic file in the merge-tree shape
(the same key twice) must raise and name both line numbers. Negative control: the real config must
pass. A guard verified only in the passing direction is indistinguishable from an assertion that never
fires.

## 5. Census hygiene

- Report failures **by class**, not just by count: one invalid config plus its merge-tree duplicates can
  be more runs than every product defect combined, so a raw "top failing workflows" table points at the
  wrong problem.
- Treat `jobs: []` / path-as-name as a **diagnosis**, never as "unverifiable for want of a log".
- When a repo lints workflow YAML, a red lint and a dead lint look identical on the badge. Read the log
  line that states how many files were checked; a lint that cannot state its scope is not evidence.

## 6. Triage a red PR before touching a file

Same branch, two events, two trees — so the pair of results localises the fault:

| `push` | `pull_request` | fault is |
|---|---|---|
| green | **red** | the **merge tree** (duplicate key, or a base the branch's tree disagrees with) |
| **red** | red | the branch's own tree |
| green | green | nothing — look elsewhere for what is blocking |

Order of operations, cheapest first:

1. **Enumerate the failing step**, not the job. A job named after a tool usually bundles several gates;
   the failing step names the real subject. Job-level conclusions make five distinct tests look like
   one defect.
2. **Check the PR's changed files.** A PR that touches neither the config nor any workflow cannot be
   carrying a config or lint defect. This single call re-ordered a whole investigation: six PRs assumed
   to share one cause turned out to touch 0 workflows and to be failing a *pin-floor* ratchet.
3. **Re-run the failed check once** to separate "stale check against an old base" from "live defect".
   A check that passes on re-run needs nothing else; one that fails again is current.
4. **If the base has moved** (a fleet-wide bump: pin floors, runner labels, a shared config), update the
   branch from the base instead of editing files. That is the whole fix for PRs whose trees predate the
   bump.
5. **Only then edit**, and prefer a move over a delete when the fix is "the same key in two places".

**Label a guard for what it actually covers.** A branch-local duplicate-key test does not catch a
merge-tree duplicate, and landing it while the observed failures are merge-only means claiming a fix
that fixes nothing. Say which class it closes and which it cannot — the same honesty a partial gate
needs anywhere else.
