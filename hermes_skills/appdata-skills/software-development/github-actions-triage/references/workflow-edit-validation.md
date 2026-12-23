# Workflow edit validation (YAML + shell)

After editing any GitHub Actions workflow, run cheap local gates before pushing; the deploy run is the only final truth, but these catch the majority of silent breakers:

- **Re-parse the edited YAML with `yaml.safe_load`.** The two silent breakers: an unquoted colon in a `name:` value (e.g. `name: Guard: /audit must be live` → `mapping values are not allowed here`) and a step misindented into the wrong job. Quote any step name that contains a colon: `name: "Guard: ..."`.
- **Validate every `run:` block as shell.** Parse the YAML, walk `jobs → steps`, collect each `st["run"]` that is a literal block, and feed it to `bash -n`. `bash -n` catches unbalanced quotes/brackets; it does not catch logic errors, so combine it with reading the rendered block once.
- **Python triple-quoted string pitfall: a trailing `\` at end of a line inside a triple-quoted string escapes the following newline and swallows it** — shell line-continuations you were trying to preserve collapse (a multi-line `curl` becomes one giant line). Write `\\` (two backslashes) in the Python source when you need an actual backslash-newline in the emitted shell, and print the file region before writing to confirm the continuations survived.
- `${{ }}` expressions are plain scalars to `yaml.safe_load`; parse failure is never caused by them.
