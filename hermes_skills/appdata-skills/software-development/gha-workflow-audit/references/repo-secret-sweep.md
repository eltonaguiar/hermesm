# Repo secret sweep — find hardcoded credentials and route the rotation

Falling out of the `os.environ.get("X", "<literal>")` bug class: a literal default in a secret-shaped
variable is either a placeholder (`demo`, `NONE`), a stale value nobody noticed, or a **live credential**
committed to a public repo. This is how to tell them apart and what to do with each.

## 1. Sweep

```bash
git grep -n -E 'os\.environ\.get\(\s*["\x27][A-Z0-9_]*(PASS|SECRET|TOKEN|KEY|BYPASS)[A-Z0-9_]*["\x27]\s*,\s*["\x27][^"\x27]+["\x27]' \
  origin/main -- '<live dirs>/*.py'
```

Parse each hit into `(file, line, env_name, literal)` and print the literal MASKED (`v[:2] + '*'*(len-4) +
v[-2:]`) with its length. Length and shape triage the list fast:

| literal | reading |
|---|---|
| `demo`, `NONE`, `<4 chars>` | placeholder — no action |
| 6-8 chars matching a known legacy password | test it before calling it live (see below) |
| 32+ chars, vendor-shaped (`sk-…`, `iF…`) | candidate live key — test liveness |

## 2. Test the two kinds differently

- **API keys:** call the cheapest authenticated endpoint. `401` / `403 Invalid API KEY` = dead or revoked;
  **`429 Limit Reach` = the key is VALID and out of quota** — that is a live credential in a public repo, not a
  dead string. Do not print the key in the output; report status and the error message only.
- **Passwords:** attempt a real login with the literal, from the same machine class the repo's jobs use. A
  `1045` rejection demotes it to "stale literal" (still bad practice, far lower priority than a live key).
  Record that result explicitly — "tested, rejected" is what stops the next audit re-raising it as P0.

## 3. Size the blast radius before writing anything up

```bash
git grep -l -F '<literal>' origin/main     # every file in HEAD
```

Expect more than the two code files: rendered HTML audit dumps, old `updates/*.md` notes and archived
snapshot directories all contain the string. **Remove it from live code only.** Do not rewrite archived
audit artefacts — they are evidence, git history keeps the value regardless, and editing them destroys
provenance without un-publishing anything. Say plainly in the report that removal from HEAD does not
un-publish the secret and that rotation is mandatory.

## 4. Removing it from code without breaking the caller

Keep the env path and make the absence diagnosable rather than silently falling back to a shared literal:

```python
FMP_API_KEY = os.environ.get("FMP_API_KEY", "").strip()
```

Then `py_compile` each touched file. If the module would otherwise send an empty key and 401 in a loop, add an
explicit warning that names the variable and points at the secret — an empty value that says so is honest.

## 5. Route the rotation privately

The value is already public, but do not amplify it with a public issue. Open a **private security advisory**:

```bash
cat > advisory.json <<'JSON'
{"summary":"Live third-party API key committed in public repo",
 "description":"<what, where, why it is live, that history and artefacts still carry it>",
 "severity":"high",
 "cwe_ids":["CWE-798"],
 "vulnerabilities":[{"package":{"ecosystem":"pip","name":"repository"},
                     "vulnerable_functions":["path/a.py","path/b.py"]}]}
JSON
gh api -X POST repos/<owner>/<repo>/security-advisories --input advisory.json
```

Returns `{"ghsa_id": "GHSA-…", "html_url": …}` — quote the id in the PR body and in the COMS note so the
owner can find the private thread. The advisory body carries the action (revoke, reissue, store as secret);
the PR body carries only the code change.

## 6. Do not bundle the unrelated low-severity hits

Stale DB-password defaults in a dozen files look like the same finding and are not: removing a default that
currently no-ops can break scripts that rely on it, and mixing it into a security PR with a live-key rotation
dilutes both. Report them separately with their measured status ("tested: rejected") and leave the change for
its own PR.
