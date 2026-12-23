# OpenCode Browse CLI (`browse`) — sibling browser-driving route

Sibling of chrome-devtools-mcp: drives a real Chrome-family browser through the browse extension, from
the terminal — useful when the target browser is behind the extension rather than a CDP debug port, or
when you want to drive the Hermes agent Chrome profile without raw CDP.

## Install

```bash
npm install -g @opencode/browse   # provides `browse`
browse version
```

Do NOT run `browse install` blindly — it pairs whichever browser the extension is installed in (defaults
to the user's everyday browser). Pair explicitly instead.

## Pair to a SPECIFIC browser (e.g. the agent profile)

1. Start `browse pair --wait-seconds 300` as a background process; read the printed code from its log.
2. Give the code to the user to enter in that browser's extension: Extensions menu → browse → Options →
   advanced → "Pair with a code" → paste → Connect. The code is single-use and expires in ~10 minutes.
3. Confirm with `browse pair --list` (the target browser appears as a new paired browser).

## Command model

- `browse tools` — list primitives (navigate, tabs, snapshot, click, fill, type, press, select, hover,
  scroll, eval, wait_for, screenshot, network, console, execute, handoff, demonstrate).
- `browse navigate <url>` — prints JSON; capture the numeric `tab` id from it.
- `browse snapshot --tab <id>` — compact outline with refs (e.g. `e18`) for fill/click.
- `browse fill <ref> "<text>"` then `browse press --tab <id> Enter` — compose + submit a chat input.
- `browse eval --tab <id> '<expr>'` — runs JS and returns its JSON value (read innerText, check hydration).
  Note: `eval` takes the expression positionally — there is no `--code` flag (see `browse eval --help`).
- `browse execute --tab <id> --code '<js>'` — drives the page but runs in a SANDBOX: no Node modules
  (`require` fails), no `Buffer`, no `document` global. Do DOM work via the separate `eval`/`fill`/`type`/
  `press` tools; for long text payloads write them to a file and pass by CLI arg, or embed base64 and decode
  with `atob` inside `eval`.

## Pitfalls

- Tab ids are not stable across calls — re-read `browse tabs` before acting.
- `snapshot` output is scoped to `<main>` and hides plain text; prefer `eval` over `document.body.innerText`
  for full-page reads (and to assert a sent prompt echoes before harvesting an answer).
- If `browse navigate` is piped, parse its JSON — the tab id is a field, not the whole output.
