# Using a chat-only model as a tool-using agent

When the tool-capable pool is thin (measured here: 2-4 verified domains out of a 45-candidate probe),
a model with `supports_tools=0` can still do agentic work if the HARNESS owns the tool loop. The router
then only ever sees plain chat traffic, which is the cheapest kind of call and the least likely to be
benched.

## The protocol

1. System/user prompt states the rules: *you cannot call functions; to use a tool reply with exactly one
   fenced `json` block and nothing else*, then one example and the tool list.
2. The harness parses the reply, executes the named tool locally, and appends the result as a new user
   turn (`tool result: ...`). Repeat until the model answers in prose or the step budget is spent.
3. Cap the loop (3-5 steps) and fail closed: a malformed block after one corrective retry ends the run.

## Parse with a decoder, not a regex

A naive `re.search(r"\{.*?\}")` fails on every realistic call because the arguments object is nested —
the non-greedy match stops at the inner brace and the JSON never decodes. That mistake scored **0/6** on
a set of models that in fact all complied.

```python
dec = json.JSONDecoder()
for m in re.finditer(r"\{", text):
    try:
        obj, _ = dec.raw_decode(text[m.start():])
    except ValueError:
        continue
    if isinstance(obj, dict) and "tool" in obj:
        break
else:
    obj = None          # then one corrective retry, quoting the parse error back
```

Same test, robust decoder: **4/6** on chat-only models (`@cf` 3B and 27B class included). The two
non-passes were an upstream 502 and a content-safety model that answered "safe" — neither is a parser
problem, and neither should be scored as a protocol failure.

## Other shapes worth trying, in order of payoff

- **Code-as-action:** ask for a Python snippet, run it in the harness, feed stdout back. Works well on
  models that code competently but cannot emit `tool_calls`.
- **Deterministic scaffolding:** the harness does all IO (fetch, read, filter) and the model only judges
  a prepared snippet. No tools needed at all, and quality is higher than free-form agenting.
- **Self-consistency + verifier:** sample N answers and pick with a rule-based checker written in Python.

## Limits to state up front

- No parallel tool calls in one turn, and no provider-side streaming of tool deltas.
- Latency is higher (one round-trip per step) and malformed output needs a retry budget.
- Multi-step reliability is below native tool calling; use it for breadth (many cheap workers), not for
  a single deep chain.
- Verify the model still clears the >=64K context gate — 92% of one catalogue served <32K and Hermes
  refuses those at spawn regardless of how good the protocol is.
