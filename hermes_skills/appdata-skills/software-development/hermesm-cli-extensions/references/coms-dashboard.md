# COMS dashboard (`coms_dashboard.py`, 127.0.0.1:8787)

Stdlib `http.server` + a single inline HTML/JS page. Read-only viewer over MQTT retained
messages; the only write path is an explicit retained publish.

## HTTP surface

| route | purpose | notes |
|---|---|---|
| `GET /` | the page | HTML is a module constant |
| `GET /api/topics?prefix=&snippets=0\|1&refresh=0\|1` | topic list with sizes, `when`, `ts` | snippets off by default; `refresh=1` bypasses the cache |
| `GET /api/note?topic=<urlencoded>` | one retained payload | falls back to the paho helper when the CLI is broken |
| `GET /api/health` | CLI path, broker reachability | resolves the `coms` CLI, e.g. `cmd /c C:\Users\zerou\bin\coms.CMD` |
| `POST /api/send` | retained publish | `{topic, message}`, 400 when either is missing |

## Wiring the page needs (each missing one is a silent "button does nothing")

- `show(name)` must call the loader for the tab: view → `loadTopics()`, health → `loadHealth()`.
  A tab that only toggles CSS classes renders an empty panel forever.
- Every card carries `data-topic` and `onclick="openNote(this)"`; the modal fetches
  `/api/note` on demand. Cards with no handler look like a read-only list, which is what the
  user will complain about first.
- The filter control must re-query the server (`applyFilter() → loadTopics()`), not re-filter
  an already-rendered slice — otherwise it visibly does nothing when every row already matches.
- Health and send panels only render after their handler runs; call them on tab activation,
  not at page load, and surface the returned `output` text verbatim on failure.

## Timestamps (every message needs one)

MQTT retained messages carry **no** publish time — there is nothing on the wire to render, so a
list of topics looks undated no matter how correct the subscription is. Build the stamp in two
tiers and sort newest-first on it:

1. Parse the topic path for `(\d{4}-\d{2}-\d{2})(?:[T_ ]?(\d{4})Z?)?` — most `notes/<date>/…` and
   `inbox/…-<date>` keys carry one. Render `2026-12-13` or `2026-12-13 16:45`.
2. For keys with no date (bare `inbox/…`, `registry/…`, root topics), fall back to a *first-seen*
   map persisted next to the script (`.coms_seen.json`) and label it `seen <timestamp>` so it is
   not mistaken for the message's own date. Persist it, or every restart re-stamps everything to
   "now" and the ordering is meaningless.

Emit both the human string (`when`) and epoch ms (`ts`) per topic — the client needs the epoch for
relative windows, and deriving it in JS from a rendered date silently loses the time-of-day.

Do not sort by size: size ordering buries the newest notes under one huge historical blob.

Show the response's own `generated_at` in the toolbar as "last updated … ET". Without it the user
cannot tell a fresh sweep from a cached one, and stale data reads as a bug.

## Pagination and time windows (the page must stay usable at ~2k rows)

Rendering every card is the reason the page "loads slow". Default to **25 per page** with a
size selector (25/50/100/250/500) and Prev/Next plus "page X / Y (a–b of N)". The client keeps
`{page, size, time, q}` in one state object; every control resets `page` to 0 and calls a single
`renderCards()` that filters → slices → renders.

Time filter options that map cleanly onto `ts`: all / past hour / past 24h / past 7 days / today
(local midnight). Topics with `ts == null` must be excluded from a window, not silently included.

## Caching

Two caches, both in-process and both with a short TTL — the MQTT sweep is the expensive part
(multi-second at ~2k topics), not the rendering:

- topic list: ~30 s TTL keyed by prefix, with `?refresh=1` to bypass, **plus a daemon thread that
  pre-warms the list at startup** so the first page load is already warm (cold 8.6 s → 0.03 s).
- note bodies: ~10 min TTL, bounded (evict oldest past ~500) — a note read costs a subprocess plus
  an MQTT round trip (~5 s), so re-opening the same card must not pay it twice.

## Robustness

- **A client that navigates away mid-response kills the server.** `wfile.write()` raises
  `ConnectionResetError` on the aborted socket; unhandled, it tears down the whole process and the
  page appears "gone". Wrap every response write in
  `except (ConnectionResetError, BrokenPipeError, ConnectionAbortedError, OSError): return`.
  Verify by opening several raw sockets to the endpoint and closing them without reading, then
  requesting again — the server must still answer.
- **A blank modal is usually a zero-exit CLI, not an empty note.** The COMS CLI can exit 0 while
  printing a traceback to stderr, so `rc == 0` with empty stdout must fall through to the paho
  reader; only a genuinely empty result on both paths is an error. Treat whitespace-only output as
  empty and surface `error` in the modal instead of rendering `(empty)`.

## Startup and staleness

- `hermesm coms web` runs it in the foreground (Ctrl+C stops it); `start_dashboard()` also exists
  for programmatic use.
- On Windows two processes can both report LISTENING on 8787. After editing the page, kill every
  pid from `netstat -ano | grep ":8787.*LISTENING"`, start one, then reload. A stale process
  serving old HTML is the usual reason a fix "didn't work".
- Do not spawn a fresh server per fix to "check it": the user reads that as console-window spam.
  One instance, then verify through browser automation (see the QA section of SKILL.md).
