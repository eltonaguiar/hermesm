# Checks that pass because there was nothing to look at

A verification can fail in the direction that reads as success: the input was empty, missing, or shaped
differently than assumed, the scan found nothing, and the report says clean. Crashes get fixed; these do not,
because the output looks like a pass. Every rule here separates *verified clean* from *nothing to inspect*.

Applies to any audit, census, capability review or gate whose result is a table of findings.

## A missing file is not an empty file

Reading a path that does not exist and treating the failed read as empty content makes "no findings" the output
for the one case most worth seeing. Symptom: the single item with no stored copy is the single item the scan
cleared.

```python
p = corpus / slug / "workflow.yml"
y = open(p).read() if os.path.exists(p) else ""      # WRONG: absent reads as clean
```

A capability census reported **"0 workflows can write"** over ten rows; the one row with no stored copy was the
one that uploads to production. Fix shape:

- assert existence; on a miss, fall back to the live source (API / `raw.githubusercontent.com`)
- if both miss, record the row as `UNKNOWN` in its own bucket, printed and counted separately
- never let `UNKNOWN` be summed into "clean" — a denominator that hides the gaps is the defect

## A dict is not a list

`for c in collection` over a JSON **object** iterates its KEYS. `json.dumps(c)` then prints a bare identifier, which
reads exactly like "the detail fields were dropped from the payload". The tell is `KeyError: 0` / `IndexError` the
first time something indexes element zero.

Before concluding a field is missing: print `type(collection).__name__`, `len(collection)`, and one full element.
A collection that renders as a series of identifiers is a dict, and `d["checks"][name]["data"]` is usually where
the detail was all along.

## A grep over a shell step sees the wrapper, not the command

Capability lives in heredoc bodies and in the scripts an invocation points at. `lftp -f /tmp/probe.script` is one
line; the `put` / `get` / `mirror` / `find` that decide what it can do are in the body above it. Judging from the
invocation line alone labelled four read-only probes destructive — and would have missed the one job that walks
the docroot.

Read the body. For inline scripts: extract from the `cat > … <<'EOF'` marker to its terminator and classify on that
text. For `curl -T` / `ncftpput` / `git push`, classify on the subcommand, not on the tool name.

## A truncating print can manufacture the defect

Slicing a line for display (`l[:120]`) can cut the closing `}}` off a valid `${{ … }}` and make it look like a
CI-breaking syntax error. Same for a truncated JSON body, a clipped traceback, a `head -c` of a log.

Before reporting a syntax/schema error, re-read the raw line and check the artefact's own state: count openers vs
closers, `repr()` the line, and ask the provider (`state: active` on the workflow). **Never report a syntax error
seen only through a display slice.**

## A string replace that does not match is a no-op, not an error

Editing code embedded in YAML / heredocs by `str.replace` fails silently: a wrong-indentation anchor returns the
input unchanged, and every surrounding check still passes — the YAML parses, the job count is the same, and a
"did it change?" test compares against a variable mutated elsewhere in the cell.

```python
assert anchor in s, "anchor not found"          # 1. copy the anchor from the FILE, indentation included
s = s.replace(anchor, new, 1)
assert new_marker in s and s.count(new_marker) == 3, "the definition never landed"   # 2. assert the specific text
compile(edited_python)                           # 3. compile what you can
```

Count occurrences: **one** where three are expected means the definitions never inserted, even though a call site
did. A green YAML is not a landed edit, and `len(s) != len(before)` is not a check of the change.

## Date the instrument, not just the answer

When every row carries the same value, the instrument is broken — not the world:

- `243 stale / 0 fresh` with every file stamped at one identical minute
- a computed rate far outside any plausible magnitude (sanity-bound rules are in `api-measurement-traps.md`)
- a per-path lookup that is suspiciously fast on a repository believed to be huge

Before acting on a uniform result, test the mechanism on two items you can reason about independently. A zero is a
measurement only when you can name what should have been non-zero.

## Print the denominator beside every count

`0 findings` is the same sentence whether the scan covered 400 rows or none. Emit `0 of 10`, `243 stale / 0 fresh /
159 unknown`, `3 checks passed / 2 failed / 5 run`, and carry the `unknown` bucket in the headline rather than in a
footnote. A verdict table whose totals do not add up to the population is a bug report about the table.
