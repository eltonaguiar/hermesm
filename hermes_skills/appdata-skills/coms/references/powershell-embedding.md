# PowerShell here-strings eat Python syntax before Python runs

`coms.ps1` embeds Python snippets inside PowerShell here-strings. An expandable
here-string (`@"` ... `"@`) interpolates `$vars` AND treats `{...}` as a subexpression,
and the surrounding argv quoting mangles single quotes inside the snippet.

Symptom: a verb dies with `File "<string>", line N, print(fSTALE ... SyntaxError: '(' was never closed`
- the Python the interpreter received is not what is in the file.

Rules:

1. Write embedded snippets with `.format()`, not f-strings, and avoid nested
   single quotes:
   `print('STALE {0:>5.0f}m  {1}'.format(age, r.get('swarmbus_id')))`
2. Or write the snippet to a temp `.py` file and invoke that - nothing to interpolate.
3. After editing any embedded snippet, run the wrapped verb END-TO-END
   (`roster --stale 60`) and grep the output for `SyntaxError`. Testing the snippet
   in isolation proves nothing about the wrapper path.
4. Keep a timestamped backup (`coms.ps1.bak-...`) before editing the script.
5. Edit only the canonical copy at `E:\AGENT_FOLDERFRAMEWORK\COMMUNICATION\coms.ps1`.
   Worktrees of the findtorontoevents repo (`E:\wt-*`, `.agents-work`, `C:\Users\zerou\repo`)
   carry older, smaller `tools/coms/coms.ps1` copies that are byte-identical to each
   other. Check size/hash/mtime before debugging or patching: a missing verb or an odd
   failure in an old copy says nothing about the live client, and fixing a worktree
   copy changes nothing on the bus.
