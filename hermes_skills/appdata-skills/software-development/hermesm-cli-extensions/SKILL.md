---
name: hermesm-cli-extensions
description: Use when adding a command to the hermesm CLI menu.
version: 1.0.0
author: Hermes Agent
license: MIT
platforms: [windows]
metadata:
  hermes:
    tags: [hermesm, cli, windows, operations]
    related_skills: [hermes-agent, coms, ai-model-benchmark]
---

# Extending the hermesm CLI

## When to Use

Use when the user asks for a new `hermesm <command>` (status checks, viewers, repair
helpers), or when an existing hermesm command misbehaves. The command is a thin
dispatcher entry plus a standalone stdlib script.

## Where the code actually lives

- **Live menu:** `C:/Users/zerou/hermes_menu.py`. The `hermesm` wrapper on PATH
executes `C:/Users/zerou/hermesm.py`, which imports `hermes_menu` from that directory.
- **`~/hermesm` is a public backup snapshot**, not the running copy. Editing it changes
nothing at runtime.

So: patch the live menu, copy each helper script to both trees, and commit in `~/hermesm`
so the backup stays honest. Check `hermesm <verb>` before claiming the command exists —
an "Unknown command" reply means you edited the backup.

## Procedure

1. Write the helper as its own file next to the menu (`C:/Users/zerou/<name>.py`),
   **stdlib only** — the menu's interpreter is a Hermes venv and third-party imports are
   not guaranteed.
2. Add one branch in `main()` next to the other verb branches, before the unknown-command
   fallback:

   ```python
   if command in ("<verb>", "<alias>"):
       script = os.path.join(os.path.dirname(os.path.abspath(__file__)), "<name>.py")
       raise SystemExit(subprocess.run([sys.executable, script] + args[1:]).returncode)
   ```

3. Forward only the flags the helper understands (`[x for x in args[1:] if x.startswith("--")]`),
   so `hermesm <verb> junk` does not explode.
4. Support `--json` from the start. The user asks for machine-readable output right after
   the human view, and retrofitting it means duplicating every branch.
5. Verify by running the real command, and prove the *discriminating* case, not just the
   happy path: for a status probe, force the busy state and show it flips, then show it
   flipping back.
6. Commit in `~/hermesm` with `git -c user.name=... -c user.email=... commit`; the repo
   has no default identity configured here. Do not push unless asked.
7. **A verb is not a feature until it is in the interactive menu.** The bare `hermesm`
   menu is a list of dicts (`{"label", "cmd", "handler"}`) rendered by `run_menu`; add an
   item there too, or the user will ask for it again. The `cmd` string is documentation
   shown by `[X] Show commands`, so put the real invocation in it.
8. For a feature with more than two actions, add a **submenu** function (print options in a
   loop, `0` returns) and point one menu item at it. Handlers do not pause for you — end
   each with `input("\nPress Enter to return to menu...")` or the menu re-renders instantly
   and the output scrolls away.
9. When the repo README already advertises verbs that the committed code does not
   implement, add the aliases rather than editing the docs down. Drift in that direction
   means someone promised a surface to users; matching it is cheaper than retracting it.

## Pitfalls

- **Every child process you launch on Windows pops a console window unless you suppress it.**
  `subprocess.Popen`/`run`/`call` of `python.exe`, a helper script, or a dashboard flashes a
  `cmd.exe` box for each spawn. Over one session that is a stream of windows stealing focus, and
  the fix is per-call: pass `creationflags=0x08000000` (`CREATE_NO_WINDOW`) and
  `stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, close_fds=True` for anything the user did
  not ask to see. Background servers get `CREATE_NO_WINDOW | DETACHED_PROCESS`. Apply it inside the
  helper too (the paho re-exec, CLI fallbacks) — not just at the launcher — because the helper is
  what runs most often.
- **Kill processes by explicit PID, never by image name.** `taskkill /IM python.exe` is refused by
  approvals because it would also kill the gateway hosting the turn; resolve the listener first with
  `netstat -ano | grep ":<port>.*LISTENING"` and kill that pid. For a job Hermes started, use the
  tracked session id instead of shelling out at all.

- **Inserting helpers at the wrong anchor silently amputates the menu.** `items = [...]` and
  the `run_menu(...)` call sit at the *end of `main()`*, indented four spaces. Pasting a block
  of module-level `def`s immediately before that anchor closes `main()` early, so the item list
  and the render call become part of the last new function — bare `hermesm` then prints nothing
  and exits 0. Anchor new functions on a real module-level boundary (before `def main():`), or
  put them after `main()` and keep `items`/`run_menu` where they are. `ast.parse` passing proves
  nothing about this; only a render does. Verify with
  `printf "0\n" | python C:/Users/zerou/hermes_menu.py | head -25` and confirm the numbered
  options appear before reporting the menu works.

- **A 200 from curl is not a working web view.** Verify the UI in a browser: click a card and
  assert the detail pane fills, switch tabs and assert each one loads its data, and read the
  console for errors. Two failure modes recur and neither shows up in an HTTP check — a
  tab-switch handler that never calls its loader (panel stays empty), and a list endpoint that
  fetches a record per row, so the page hangs and reads as "broken". Keep list endpoints O(1)
  (make snippets/detail opt-in via a query flag) and load detail lazily on click.

  Playing it back is cheap and stays reproducible: write one script that asserts each behaviour
  and prints JSON pass/fail, then run it with
  `npx -y -p playwright@1.49.1 node dashboard_ui_test.js`. Launch with
  `chromium.launch({ channel: 'chrome', headless: true })` and fall back to the bundled chromium
  inside a try/catch, so a machine without the downloaded browser still runs. Assert on text
  length (detail body > 200 chars) rather than on "the element exists" — an empty container
  exists too.

- **Never use `waitForSelector('#modal.hidden')` to assert something closed.** Playwright's default
  state is `visible`, and an element with a `hidden` class can never be visible, so the assertion
  times out on a *passing* behaviour. Read the class directly
  (`page.evaluate(() => el.classList.contains('hidden'))`) or pass `{ state: 'attached' }`.

- **Do not spawn a new server instance to check a fix, and do not spin up the app's port for QA at
  all if the user has an automation surface already open.** Repeated `Popen` launches to "just
  test it" read as console-window spam and duplicate listeners; the user's standing instruction is
  to drive QA through the existing browser-automation endpoint instead. Start one instance when the
  feature needs to be live, then reuse it for every check.

- **In a repo other agents write to, commit only your own paths.** `git add -A` in a shared
  tree picks up other agents' work-in-progress (modified docs, untracked scratch) and pushes
  it under your message. Add the explicit file list, then confirm with `git status --porcelain`
  that nothing else is staged. Fetch first; if `HEAD..origin/main` is non-zero, rebase before
  pushing rather than forcing. If the file you are editing already carried a small uncommitted
  change, read the diff before you touch it: keep it when it is coherent with the work (reverting
  someone's fix to make your own commit tidy is a loss), and say so in the commit body and the
  report so the author can recognise it.

- **Two processes can both hold LISTENING on the same loopback port on Windows.** After changing a
  server's code, run `netstat -ano | grep ":<port>.*LISTENING"`, kill *every* pid listed, start one
  process, then re-request the endpoint. Otherwise a stale instance answers and a correct patch
  looks broken — an empty page from a fixed server is this, not a logic error.
- **Fix a shared CLI's broken dependency at the consumer, not in the shared script.** When a
  framework script (`coms.ps1`) shells out to a `python` that lacks a package, editing that script
  changes behaviour for every other agent on the box. Give the viewer its own fallback instead:
  try the CLI, and on exception *or an empty result* call a self-contained helper that carries its
  own dependency (with the env-stripping re-exec above). The fallback also covers the case where
  the CLI exits 0 having done nothing.
- **A web viewer needs a launch verb, not just a script.** Wire `<verb> web|dashboard|ui` to run
  the HTTP server in the foreground so Ctrl+C stops it, and keep the CLI view as the default
  branch. A dashboard nobody can start does not exist.
- **Do not attach a log-line watch pattern to a long-running server.** A pattern like `dashboard`
  matches the readiness line *and* every access-log line afterwards, so the chat fills with
  notifications until the gateway rate-limits the process and disables the pattern. Launch servers
  with no watch pattern (or one that can only match once, e.g. `listening on`), and when a second
  copy is not needed prefer a detached process over a tracked background session.
- **Re-execing another interpreter fails silently while inheriting the venv env.** A child
  `python.exe` started with the caller's environment keeps `PYTHONHOME`/`PYTHONPATH`,
  cannot find its own stdlib, and exits 0 with no output — indistinguishable from success.
  When a helper must run under a specific interpreter (e.g. one with `paho`), call it with
  `env={k: v for k, v in os.environ.items() if k.upper() not in ("PYTHONHOME", "PYTHONPATH", "VIRTUAL_ENV")}`
  plus a re-exec guard env var. `os.execv` has the same problem and is harder to debug.
- **A zero exit code is not evidence the command ran.** An empty result with rc 0 is the
  signature of the interpreter/import failure above; assert on the expected output line
  before reporting success.
- **Probe over HTTP, never parse a process name.** For "is this service up", hit its own
  endpoint (`/health`, `/api/ps`, `/v1/models`) and quote the status code; a running
  `ollama.exe` proves nothing about which port answers. Probe the path the server actually
  serves: `llama-server` answers `/` with **404** and `/health` with `{"status":"ok"}`, so a
  root-path probe reports a live model server as "down" and hides it from the report entirely.
- **A printed URL must match the bind address.** Read `ss -ltn` and derive reachability from
  it: `0.0.0.0` is LAN-callable, `127.0.0.1` is not, and printing `http://<lan-ip>:<port>` for a
  loopback-bound service sends the user to a dead address. For loopback services print the
  tunnel instead (`ssh -L <port>:127.0.0.1:<port> user@host`) and say "reachable on that host only".
- **The AI status exists twice; patching one copy leaves the menu stale.** `hermes_menu.py`
  carries its own inline status renderer (the `Local AI status` item) *and* the repo has
  `maintenance/ai_status.py`; they drift independently. Fix the copy the menu actually calls,
  mirror the change into the other, and verify by rendering the menu option — running the
  standalone script proves only that the script works.
- **Extending the gx10 section is a three-place edit.** The remote data comes from a bash snippet
  (`REMOTE_PS`), is parsed line-by-line (`PORT`/`key=value` branches), and is rendered in the
  display block. A new probe added only to the snippet prints nothing; added only to the display
  it prints blanks. Add all three, keep new fields on their own `KEY=value` or `PREFIX …` line so
  the existing parser can be extended by one branch, and re-run the command to confirm the new
  section renders with live values.
- **"Is it running right now" needs a load signal, not a liveness one.** On a GPU host,
  read `nvidia-smi` utilisation **and** power draw over several fast samples (0.25 s): an
  idle consumer card sits near 25 W, a real generation pins ~97% and 100 W+. Util alone
  misses short bursts, and a loaded-but-idle model looks identical to a busy one without it.
- **"Did it run recently" is not in most APIs — record it yourself.** Keep a small state
  file (e.g. `%LOCALAPPDATA%/hermesm/<name>_state.json`) updated on every invocation with
  the last time a busy state was observed. Ollama's `/api/ps` `expires_at` is the exception:
  it resets on each request, so last use ≈ `expires_at` minus the keep-alive.

- **Print for the operator, not the API.** Provider field names are jargon: `expires_at`, `size_vram`,
  `utilization.gpu`. Translating them is part of the command, not a nicety — the user reads the output
  once and must not have to ask what a column means. Render each metric as a sentence with its meaning
  and its baseline ("keeps itself warm until 14:06, then unloads — 5 minutes after its last request;
  each request resets that clock"), give every host a one-line SUMMARY ("no local AI service is
  running" / "2 models loaded, none generating"), and keep a short WHAT THE NUMBERS MEAN legend at the
  end for GPU %, watts, VRAM and warm-until. A raw `expires_at` timestamp is the failure case: the
  value is correct and the output is useless.
- **Every timestamp renders as `YYYY-MM-DD HH:MM:SS EST`. Never let a raw RFC3339 / ISO / `Z` string reach the
  user** — they read `2026-12-13T19:06:28.844727251Z` as broken output and will say so. Convert at the boundary
  and treat the untouched upstream value as a bug, not a fallback.
- **`datetime.fromisoformat` rejects two shapes that real APIs emit, so a bare `try/except` echoes the raw
  string.** Ollama and similar services send nine fractional digits (`…28.844727251Z`) and offsets without a
  colon (`+0000`); `fromisoformat` raises on both, the except branch returns the original text, and the ISO
  string lands in the human view. Normalise before parsing: `s.replace("Z", "+00:00")`, truncate the fraction
  with `re.sub(r"(\.\d{6})\d+", r"\1", s)`, and rewrite a trailing `([+-]\d{2})(\d{2})$` to `\1:\2`. Then format
  with a fixed `timezone(timedelta(hours=-5))` so the label and the offset cannot disagree. Prove it with the
  exact bad input the user pasted, not a tidy one.
- **State what an observation covers, not just when it happened.** "no work seen yet" reads as a claim
  about the machine; it is a claim about this tool. Label the block with its scope ("only what THIS
  tool has observed; it knows nothing before it was first run") and say the alternative explanation
  ("either it is idle, or its work happened before the tool first ran"). Same for a derived value: an
  inferred "last request" that computes to a *future* time must be reported as "used within the last
  few minutes", never as a future timestamp.

## Worked examples

- `hermesm ai` — `ai_status.py`: probes Basalt/Ollama/LM Studio/vLLM/llama.cpp on
  Windows and the same ports on gx10 over SSH in one call, prints port + base URL + model
  per engine, labels BUSY/IDLE from the GPU signal, and remembers the last busy time.
- `hermesm coms` — `coms_status.py`: read-only bus viewer (`summary`, `notes --since`,
  `read <topic>`, `inbox`, `roster`, `search <text>`, `ls [prefix]`) using paho with a 6–8 s
  subscribe window. Read-only by construction: it never publishes. `hermesm coms web` launches
  the browser dashboard on `127.0.0.1:8787` instead.

Dashboard specifics (routes, the JS wiring that each "button does nothing" traces back to,
port-conflict handling): see `references/coms-dashboard.md`.
