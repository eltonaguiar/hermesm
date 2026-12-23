# delegate_task model routes — verified 2026-12-05

Source: Hermes fallback chain (`hermes fallback list`) + FreeLLMAPI router (:31415) + empirical subagent tests.

## delegate_task `option` tokens (resolved models)

| option | resolves to | status | notes |
|---|---|---|---|
| `paidcheaper` | mercury-3 | ✅ primary paid | most reliable; **cap ~1 concurrent child** |
| `paid` | direct provider | ✅ | complex items, higher concurrency |
| `subq-savant` | custom:subq / subq-savant-1.4 | ✅ paid | **Subq-Savant API**, high quality, credit-dependent. **Never `subq-savant-direct`** — no endpoint serves that id (404 from api.subq.ai, 400 from the :4000 gateway); it produced 68 hard, non-retryable failures fleet-wide on 2026-12-09. Only `subq-savant-1.4`, `subq-savant-latest`, `subq-snap-*` are listed by `/v1/models`, and 1.4 can take >20 s to first token, so give it a 60 s+ timeout. |
| `ollama-cloud` | ollama-cloud / glm-5.3-flash:cloud | ✅ paid | **Ollama Cloud subscription**, large context ($3.42 balance — limited, will exhaust) |
| `small` | pollinations openai-fast | ⚠️ short briefs only | CONTEXT_OVERFLOW systemic; fails at spawn with large parent history |
| `fast` | proxy token | ❌ 401 auth |
| `KILO` | — | ✅ verified 2026-12-10 | earlier 401 was transient/stale creds; completed a 1 870 s research task (31 api_calls) on 2026-12-10 — assume OK until a probe says otherwise |
| `try` | grok/xAI | ❌ 400 bad key |
| `pool-nvidia` | nemotron-3.5-lightning | ✅ verified 2026-12-10 | completed 400 s+ research tasks (infra map, pick design); a good non-free fallback when the free pool is paused |
| `pool-apertis` | gemini-3.5-flash-lite | ✅ verified 2026-12-10 | completed a 350 s research task (gates map); same class as `fr-gem` but a distinct pool route |
| `fr-luna` | gpt-6-luna | ❌ 404 model_not_found | stale catalog entry (2026-12-10); do NOT re-dispatch unchanged — swap route or parent-backfill |
| `fr-mm` | minimax-m3.1-flash | ❌ 400 provider_bad_request | rejects the request unless a reasoning level is set (low/high/max); swap route rather than retrying |
| `localfree` | local ollama | ⚠️ suspended | off-limits by standing rule |
| `fr-giant` | `auto:giant context` (819K ctx profile) | ✅ verified 2026-12-05 | served nvidia/nemotron-3-ultra-550b-a55b |
| `fr-fast` | `auto:fast` | ✅ verified 2026-12-05 | served qwen/qwen3.8-27b |
| `fr-ds` | deepseek-v4.1-flash-1017 | ✅ verified 2026-12-05 | served deepseek-v4-1-flash-1017 |
| `fr-glm` | glm-5.3-flash | ✅ verified 2026-12-05 | served zai-org/GLM-5.3-Flash |
| `fr-gem` | gemini-3.5-flash-lite | ⚠️ 429 rate-limit | served gemini-3.5-flash-lite |
| `fr-nv` | nvidia/nemotron-3-ultra-550b-a55b | ✅ verified 2026-12-05 | served nvidia/nemotron-3-ultra-550b-a55b |
| `fr-auto` | `auto` | ✅ verified 2026-12-05 | router auto-pick |
| `fr-more` | `auto:more` | ✅ verified 2026-12-05 | router auto-more |
| `fr-reliable` | `auto:reliable` | ✅ verified 2026-12-05 | router auto-reliable |
| `fr-largectx` | `qwen3.8-27b` (default, 1M ctx, 6.0M/mo, no RPM) | ✅ verified 2026-12-05 | served qwen/qwen3.8-27b |

## FreeLLMAPI router (:31415) — large-context profiles (probe daily)

| profile / model | ctx | serves (sample) | health |
|---|---|---|---|
| `auto:fast` | large | gpt-oss-120b | ✅ 0.79 s |
| `auto:giant context` | ≥512K | nemotron-3-ultra-550b-a55b | ✅ |
| `gemini-2.5-flash` | 1M+ | — | ✅ |
| `auto:reliable` | — | — | ✅ FreeLLMAPI profile |
| `auto:cheap` | — | — | ✅ FreeLLMAPI profile |
| `auto:coding` | — | — | ✅ FreeLLMAPI profile |

## Git worktree + cherry-pick pattern (verified 2026-12-05)

When a feature branch has conflicts with `origin/main` but you need clean commits for PRs:

1. `git worktree add <path> -b <branch-name> origin/main` — creates clean worktree on main
2. `git cherry-pick <commit-hashes>` — apply only your commits cleanly
3. `git push origin <branch-name>` — push the clean branch
4. Open PR from that branch

This avoids massive rebase conflicts and preserves original commit authorship/dates. Used successfully for:
- `hermes-fixes-20261205` (E14 + KYT fixes, 2 commits)
- `hermes-p1-metrics-20261205` (P1 metric remediation, 3 commits)
- `hermes-r7-artifacts-20261205` (R7 artifacts, 1 commit)
- `hermes-reconcile-20261205` (data reconciliation, 1 commit)

## JSON diff minimization (verified 2026-12-05)

When editing JSON files that must preserve original formatting (indent, CRLF, key order):

```python
orig = open(path, "rb").read()
uses_crlf = b"\r\n" in orig
# Detect indent from first quoted key line
indent = 2
for line in orig.replace(b"\r\n", b"\n").split(b"\n")[1:40]:
    stripped = line.lstrip(b" ")
    if stripped.startswith(b'"') and b":" in stripped:
        indent = len(line) - len(stripped)
        break
s = json.dumps(data, indent=indent, ensure_ascii=False)
if uses_crlf:
    s = s.replace("\n", "\r\n")
open(tmp, "w", encoding="utf-8", newline="").write(s)
```

This reduced a 238K-line diff to 465+/238- lines across 32 files by matching each file's native indent (1-space, 2-space) and CRLF line endings.

## Variant falsification honesty rule (2026-12-05)

**Never promote a strategy to ACCUMULATING on unverified reproduction numbers.** If a faithful reproduction of a claimed variant fails (different n, t-stat, net bps), the resulting submission must carry:
- `status: OBSERVE` (not ACCUMULATING)
- `status_note` documenting the discrepancy vs the claim
- `evidence.trades` populated with REAL trades from the reproduction, or `trades_present: false` with a note explaining why

Applied to gold/silver ratio KEEP variants: both failed faithful GC=F/SI=F reproduction (V1 t=-1.59 vs claimed 1.86; V5 t=-0.64 vs claimed 1.51); both staged as OBSERVE with honest discrepancy notes.

## COMS note

Durable copy: `notes/2026-12-05/hermes-model-routes-2026-12-05`
Pointer: `mentions/all` (single slot, overwritten — read notes topic for truth).