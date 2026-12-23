# Harness pitfalls on this Windows host

## write_file failing on this host: retest with a 2-line probe, then use the Python writer

At time of writing, `write_file` returns `Failed to write file: /usr/bin/bash: -c: line 77: syntax
error: unexpected end of file from `if' command on line 76` with `bytes_written: 0` for ANY content —
a 2-line probe fails exactly like a 6 KB script, so it is the tool's bash wrapper rather than your
payload. **Retest first** (write two lines to a scratch path); if it now succeeds, drop this workaround
and use the tool. If it still fails, do not burn turns re-quoting or re-wrapping the payload — switch to
the writer below.

Workaround that works from `execute_code`:

```python
code = r'''...the whole file...'''
open(path, "w", encoding="utf-8", newline="\n").write(code)
import py_compile; py_compile.compile(path, doraise=True)   # for .py
```

For JSON artifacts use `open(path, "w", encoding="utf-8", newline="\n").write(json.dumps(obj, indent=1))`
then re-read and hash it. Always write LF: Windows text mode stores CRLF and a sha256 read-back then
fails on line endings alone.

Consequence for delegation: every child brief on this host must repeat "write with Python json.dump,
never the write_file tool". A child that ignores the rule returns `status=completed` with no artifact.

## Generating a script from inside agent code: braces, and the path py_compile cannot see

When you write a helper script by emitting Python source into a file (a watchdog, a fetcher, a
scheduled job), the emitting string is usually an f-string, and any literal braces in the GENERATED
code must then be doubled. `env.update({{"MODE": "self-chat"}})` emits `{{...}}` — which is *valid
syntax* (a set containing a dict) and compiles clean, then raises `TypeError: unhashable type: 'dict'`
at runtime, on exactly the branch the script exists to handle. It was found only by running the failure
path, not by `py_compile`.

Rules:

1. Generate with plain concatenation or a raw triple-quoted string plus `.replace()`, not an f-string,
   whenever the emitted body itself contains dict literals, `{{ }}` format fields or nested templates.
2. `py_compile` proves syntax, nothing else. A generated script is untested until the branch it was
   written for has actually executed — kill the service, force the error, or drive the failure path
   deliberately, then assert the intended effect.
3. Grep the emitted file for `{{` / `}}` after writing; a doubled brace that survived emission is the
   signature of this bug.
4. Same class, different symptom: a dict comprehension inside an f-string raises `NameError` on the
   loop variable. If a generated line references a name you never defined, suspect the emitter before
   the logic.

## Read a child's artifact only after its completion notice, and hash it

A child can rewrite its JSON after first creating it. Reading the file the moment it appears yields a
plausible-but-wrong snapshot: one artifact read at 54.4 KB carried pass counts of 66/32/19/19/16 across
N=1/10/100/164/536, and the final 55.8 KB version carried 66/0/0/0/0. The mid-write numbers had already
been published before the correction.

Rules: take the sha256 the child reports in its completion message and compare it to the file before
quoting anything; if it differs, the artifact moved and every figure is provisional; if a file is still
growing between two reads seconds apart, quote nothing from it yet. Any figure that changed direction
gets an explicit correction on the same channel that carried the original claim.

## A child's summary can contradict its own artifact

Summaries are generated after the computation and are not checked against the file. One child's table
listed a positive median for an era while its summary said no era was positive. **Read the fields and
re-derive the headline; if the two disagree, the table is the evidence and the summary is a defect to
report.** The same applies to a child's per-era or per-class numbers: confirm whether they are gross or
net (a 0.07–0.30 pp gap is usually embedded cost, not a disagreement) before calling them unreproducible.

## Re-derive the child's denominator, not just its arithmetic

A child that reports a metric also chose the free parameter inside the method, and that choice can move
the answer more than the data does. Worked case: a portfolio CAGR needs a concurrency estimate; the child
implicitly used ~3.75 against a measured 2.45, which understated one row's CAGR by ~14 pp and its Sharpe
by 0.3. The arithmetic in its file was internally consistent — only the input was wrong.

Rules: (1) name the method's free parameters in the brief (here: weight, concurrency, mark frequency,
span) so the child has to state them; (2) on delivery, recompute the two or three load-bearing rows
yourself from raw data rather than re-reading its formulas; (3) when the parent and child disagree, publish
the parent figure and mark the child's row as not reproduced with the measured parameter beside it;
(4) prefer the parameter you can measure directly — an interval sweep over entry/exit events beats a
`n / span × hold` proxy, which is wrong in both directions on lumpy books.

## A child reports 'input missing' after its own search was killed

A child given an exact 15 MB CSV path claimed the repo and file did not exist. Its transcript showed it
had launched `ls -R "C:/Users/zerou"` and `find "C:/Users/zerou" -type d -name anti_repo` as background
processes, read their still-empty output, and concluded absence; the processes were terminated with the
child. Recursive scans of a home directory cannot finish inside a subagent lifetime.

Rules: (1) briefs must say "verify inputs with os.path.exists plus a direct open; never recursive find
or ls -R"; (2) a child's "file is missing" claim is UNVERIFIED until the parent runs `os.path.exists`
itself; (3) a 3-second "completion" on a compute task is a refusal, not a result.

## Fleet-state 429 is not route choice

Errors observed within one day, all on the local router: `HTTP 429: 7 keys are paused`, `13 keys`,
`25 keys`, `26 keys`, `28 keys are paused by provider free limits`, plus `HTTP 402` from axforge for an
empty prepaid balance. A route that answered HTTP 200 in a probe minutes earlier still died mid-run after
~15 tool calls.

Mitigations that actually help: probe each route immediately before dispatch; stagger dispatches 15-20 s;
expect roughly one in three to die even when warm; keep the parent able to recompute the deliverable
(the backfill is the plan, the child is the bonus); verify the artifact path and sha256 rather than
trusting `status=completed`.

Report the rate honestly when the user asks for stability: count dispatches, deliveries by children, and
failures by cause (fleet 429, provider billing, config gate, hallucinated missing input). A round where
one of three delivers is normal on a shared free pool, and saying so is more useful than implying the
harness was fine.

## LiteRouter context-trimming gate looks like a dead model

`deepseek-v4-flash-0731` (option `fr-ds0731`) answers `**Chat memory setup required for this model**` and
finishes in ~3 s with no artifact. It is a dashboard config gate: set Model settings > Context trimming >
System prompt and Chat history above 1, or use the `:full-context` / `:payg` variants. Do not mark the
provider dead and do not re-dispatch the same route unchanged.

A `HTTP 402 ... tokens included for this period are used up` from a second provider is a billing state,
not a model death: mark that route out for the round and say where to top up, then move the work to the
parent rather than burning three attempts on it.
