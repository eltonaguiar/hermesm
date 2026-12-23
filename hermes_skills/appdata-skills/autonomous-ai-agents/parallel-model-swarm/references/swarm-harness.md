# Swarm harness lifecycle (reference)

Detailed companion to SKILL.md. One worker = one model = one worktree = one folder.

## 0. Preconditions

- `git` available; repo has `main` and a remote.
- `python3` with `requests` + `yaml` (probe imports first; the Hermes venv python may differ).
- Provider reachable; keys only in env vars named by the roster.

## 1. Roster

```yaml
task: EXAMPLE_RESEARCH
mode: digest_synthesis
max_parallel: 3
max_output_tokens: 1500
request_timeout_s: 900
agents:
  - {id: llama31-8b__ollama__hermes, model: "llama3.1:8b", provider: ollama,
     base_url: "http://localhost:11434/v1", api_key_env: "", wt: 2, focus: "order of operations"}
```

## 2. Worktree

```python
wt = repo.parent / f"wt-{agent_id}"          # sibling of the repo, native path
git("worktree", "add", "-B", f"agent/{agent_id}", str(wt).replace("\\", "/"), "main", cwd=repo)
```

If the branch already exists but the worktree was removed, retry without `-B`.

## 3. Prereq gate (write `00_PREREQ/PREREQ.md`)

| Check | How | Consequence |
|---|---|---|
| HTTP | `GET {base}/models` | if 401/403 the key is bad — stop, do not count it as "model failed" |
| Model present | list ids | fail fast with the exact id |
| Context | Ollama `POST /api/show` → `*.context_length` | small context → short output, digest truncation |
| Tools | `capabilities` from `/api/show` | no tools → no tool loop, digest only |
| Browse | harness inspection | NO → digest-synthesis mode + supply evidence |
| Budget | ledger status | no slot → wait or lower parallelism |

## 4. Plan + clarifications (before generation)

`PLAN.md`: goal, output format, phases, risks, success criteria, capability verdict.
`CLARIFY.md`: blocking questions or "none"; record the backup plan even if unused.

## 5. Evidence digest (backup plan)

When workers cannot browse, the orchestrator fetches sources and distils a tagged digest:

- tag every source `[S1]…[Sn]` with title + URL at the bottom
- include only facts needed to produce the deliverable, grouped by section
- state the release/version and date of the evidence
- end with the hard rule: *use only this digest; mark gaps; never invent URLs/properties/defaults*

Copy it into each worker's `research/EVIDENCE_DIGEST.md` and store the raw response in
`research/RAW_RESPONSE.md`.

## 6. Call

```python
with budget.acquire(provider, model=model, est_tokens=out_tokens + len(prompt)//4):
    r = requests.post(base + "/chat/completions", headers=auth, json=payload, timeout=timeout)
```

Strip ` thinking...<｜end▁of▁thinking｜>` before writing the deliverable; keep the raw text.

## 7. QA gates

```python
sections = {name: bool(re.search(rx, doc, re.I)) for name, rx in REQUIRED}
urls = set(re.findall(r"https?://[^\s\)\]\"'<>]+", doc))
invented = [u for u in urls if u.rstrip(".,") not in digest_urls]
overlap = shingle_overlap(doc, digest_text)   # 8-word shingles
verdict = "PASS" if all(sections.values()) and quality_ok and not invented else "PARTIAL"
```

Quality gates that actually discriminate: word floor, citation count, domain tokens, an insert/update
table where relevant, no invented URLs. Headings alone prove nothing.

## 8. Commit / report

- `git add agents/<id>` only; commit on `agent/<id>`; push with `GIT_TERMINAL_PROMPT=0`.
- Report table: agent, model, provider, status, sections, quality, words, tags, overlap %, invented,
  push. Include the ledger snapshot.
- Status values that matter: `ok`, `model_error`, `budget_error`, `worktree_error` — do not collapse
  them into "failed".

## 9. Parallelism reality check

- `max_parallel` is a cap, not a guarantee: Ollama can serialise, free tiers rate-limit.
- Keep output short for 8B models; they copy the digest and will consume the full token cap.
- With a digest, expect high extractive overlap from small models. That is a measurement, not a
  failure — but it is not synthesis, and the report must say so.
