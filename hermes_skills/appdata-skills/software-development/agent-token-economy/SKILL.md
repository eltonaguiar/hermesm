---
name: agent-token-economy
description: "Cut an agent loop's token cost: payloads and tool defs."
version: 1.0.1
author: Hermes Agent
license: MIT
tags: [tokens, context, compression, mcp, efficiency]
metadata:
  hermes:
    tags: [tokens, context, compression, mcp, efficiency]
    related_skills: [ai-model-benchmark, subagent-orchestration]
---

# Agent Token Economy

## When to Use

Use when asked to:
- evaluate or wire up a context-compression tool (Headroom, context-mode, LLMLingua-style squeezers)
- reduce what an agent loop costs per turn
- audit MCP tool definitions for description quality or definition-size overhead
- decide whether a repo is adoptable at all (library vs IDE plugin vs MCP server) before measuring it

Two costs dominate a long agent session: the **tool definitions** loaded every turn, and the
**large tool outputs** replayed through history. This skill covers measuring and cutting both,
and the rules for deciding whether a compressor is safe to adopt.

## Rule 0 — settle the interface before measuring anything

A README's numbers are worthless if the thing cannot be called from our loop. Classify first, in
one step, from the repo itself:

- `pyproject.toml` + a wheel on PyPI → **in-process library**, adoptable anywhere.
- `package.json` with no `bin` and no `main`, plus `hooks/` / `plugins/` dirs → **plugin for named
  IDEs only**. Not adoptable without switching harnesses. Read `license` too: Elastic-2.0 is
  source-available, not OSS, and carries commercial restrictions.
- `bin`/`main` present → CLI or MCP stdio server; check whether the only entry point is
  `serve` + JSON-RPC (then it is a service you must restructure calls around, not a function).

Report this verdict before quoting any compression ratio — "compresses 70%" is meaningless for a
thing that only runs as an IDE hook.

Install libraries with `pip install --only-binary=:all: <pkg>` for the first attempt: it fails fast
and loudly instead of silently compiling, which tells you whether binary wheels exist for this
platform.

## Measure on the payloads you actually have

Run the compressor over real files from the work, not a README demo — a 1.5 KB log and a 494 KB
JSON behave completely differently. Always capture tokens before/after from the library's own
counter, and note that small inputs are frequently a **no-op** (0 saved); that is the tool being
conservative, not a bug.

Headroom (`headroom-ai`, verified 0.46.0, in-process plus CLI/proxy/MCP): 27% on a heterogeneous
494 KB catalog JSON, 42-49% on tabular bar data, 0% on a 1.5 KB log or 3.5 KB markdown.

## The losslessness boundary is the container shape, not the data

This is the finding that decides adoption. Verified by round-tripping through
`headroom.transforms.compaction_codec.expand_compacted` and deep-comparing to `json.loads`:

| payload shape | saving | recoverable |
|---|---:|---|
| bare array of uniform objects (200 rows) | 42% | **yes** — rows returned, deep-equal |
| bare array, 2,400 rows (~433 KB) | 42% | **yes** — deep-equal |
| same array wrapped as `{"k": [...], ...}` | 49% | **no** — `expand_compacted` returns None |
| heterogeneous nested JSON | 27% | **no** — fields silently vanish |

So: serialise homogeneous rows as a bare array (`json.dumps(rows)`) and the compression is provably
reversible. Wrap the same rows in an envelope, or feed a config-shaped object, and you keep the
saving but lose the recovery path — and the loss is silent (an exact numeric field was gone entirely,
not rounded, with no warning).

### How to prove it on a new payload shape

Call the expander, not the summary field, and compare against the parsed original:

```python
from headroom.transforms.compaction_codec import expand_compacted
text = json.dumps(rows)                      # bare array is the shape that can round-trip
r = headroom.compress([{"role":"assistant","content":text}], model="<model>", model_limit=200000)
rec = expand_compacted(r.messages[-1]["content"])
print(rec is not None, rec == json.loads(text))     # True/True = provably reversible
```

`expand_compacted(...) is None` means the content is not in the dense `[N]{schema}` format, i.e. no
recovery path exists for that shape — treat None as a **verdict** (not recoverable), not as an error.
The top-level `headroom.expand_compacted` and the codec one agree on this; use the codec path when
the result must be rows.

When probing for silent loss, probe **numbers, not strings**. In the lossy case every string field
survived (tool names, repo slugs, product names all still present) while an exact integer count was
gone — and not merely reformatted, since the rounded and comma-grouped variants were absent too. A
probe list of readable identifiers will report a clean payload that has already lost its numbers.

## Rules for enabling a compressor in our loop

1. **Allowlist by payload type, never a global wrapper.** Enabling it for everything is how a field
   disappears from data you needed.
2. **Assert retention per call.** Probe a few known values from the original against the transformed
   text (or the expanded copy) and abort the compression if any is missing. Cheap, and it converts a
   silent corruption into a visible fallback.
3. **`lossless=True` with `saved=0` means it declined to compress.** That is not a guarantee that
   it compressed losslessly — read both fields together. A mode that guarantees round-trip will
   simply refuse the payloads it cannot reverse.
4. **Treat the model-facing text as a new format.** The output is a dense `[N]{schema}` header plus
   CSV rows, not JSON. Downstream code must call the expander; anything that `json.loads` the
   content will fail. Do not hand a compressed blob to a parser without expanding first.
5. **Budget the CPU.** ~1-3 s per 1.2 MB call; fine at turn boundaries, not per message.

## Tool-definition overhead

Tool schemas are a per-session cost. Grade a real catalog rather than eyeballing descriptions:

```bash
python <best-of-Agent-Harnesses>/skills/tool-design-checker/scripts/tools_check.py \
  lint --server '"C:\path\to\server.exe" --mcp' --timeout 60
```

`--tools <file>` accepts an MCP `tools/list` result, an OpenAI function list, or an Anthropic tool
list — so it works on a generic catalog, not only coding-agent configs. It grades each tool
(100 minus 30/high, 12/medium, 4/low) and reports a token estimate for the whole list.

What it actually finds, typically: one-sentence descriptions, no statement of what is returned,
and **list/search tools with no `limit`/`cursor`**. Those are the cheapest fixes with the largest
payoff — a limit param bounds the output size, which is the same problem as payload inflation.

Read the lowest-grade tools first; fixing four descriptions beats rewriting the catalog.

## Pitfalls

- **Do not adopt a compressor, or reject one, on a single payload.** The same library was 0% on one
  input and 49% on another in the same run. Sweep at least three shapes (small text, tabular, nested)
  before writing a verdict.
- **A child agent's "verified lossless" claim is a lead, not a fact.** Re-run the round-trip yourself
  on your own payloads before adopting — the original claim held for a homogeneous array and did not
  reproduce on any other shape.
- **Distinguish "keeps data in a store" from "compressible".** A sandbox-plus-FTS5 tool can report
  99% byte reduction while the model-facing reply is a truncated preview; recovery then costs dozens
  of paged calls. That is a workflow redesign, not a compression layer — say so.
- **Size the tool catalog when adding MCP servers.** Every server adds definitions to every turn;
  a 10-tool server is ~1.7 K tokens before any call is made.
