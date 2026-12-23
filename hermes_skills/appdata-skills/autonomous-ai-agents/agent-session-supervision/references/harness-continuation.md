# Harness continuation — exact mechanisms

## GitHub Copilot CLI

Verified surface (1.0.49): `--autopilot`, `--max-autopilot-continues <n>` (default 5),
`--allow-all` / `--yolo` (= `--allow-all-tools --allow-all-paths --allow-all-urls`),
`--no-ask-user`, `--output-format text|json`, `--resume[=<id>]`, `--continue`.

```bash
copilot -p "<task>" --autopilot --yolo --no-ask-user \
        --max-autopilot-continues 10 --output-format json
```

- Autopilot controls **continuation**; `--allow-all` controls **approvals**. Neither implies the
  other - a session can be fully permissioned and still stop after each step.
- When the tool loop ends without a `task_complete` call, the CLI injects a synthetic user
  message ("If you were planning, stop planning and start implementing ... you aren't done until
  you have fully completed the task") and restarts the loop. Cap it with the continues/credit flags.
- `/goal <objective> --max-ai-credits N` sets a spend-capped objective; `/goal on|off` toggles
  autopilot. `--plan --mode autopilot` plans first, then continues without approval.
- Quota exhaustion surfaces as a `402 ... quota_exceeded` line in the output while the process
  still exits 0 with `Changes +0 -0`. Parse the output; the exit code lies.

## Copilot SDK

Two completion signals, easily confused:

| Event | When | Use |
|---|---|---|
| `session.idle` | **always** when the tool loop ends; ephemeral | the reliable "ready for the next message" signal |
| `session.task_complete` | only when the model explicitly calls the tool; persisted | the semantic "done" signal |

So the supervisor rule is: on `idle` without `task_complete`, decide whether to send another
prompt. Budget continuations (`Autopilot.MaxContinues`, default 5) and never treat `idle` alone
as done.

## Claude Code

- A `Stop` hook can block the turn from ending (non-zero exit / JSON `decision: "block"`, with a
  `reason` that becomes the model's next input).
- Guard with `stop_hook_active` in the hook input (true when the continuation was itself caused
  by the hook) plus your own counter; Claude Code force-ends after ~8 consecutive continuations.
- Make the hook condition a **verifiable check** (tests, build, lint), not a vibe: "block while
  `pytest -q` fails and attempts < 3" is a rule; "block until it feels finished" is an infinite loop.

## VS Code Copilot Chat

- Raise `chat.agent.maxRequests` well above the default, and auto-approve only an explicit
  allowlist of commands/paths. Verify current key names in the Settings UI - they change between
  releases, and a stale name is silently ignored.
- Put the definition of done and "no plan-only turns; don't re-run an unchanged command" in
  `.github/copilot-instructions.md` (repo) or the workspace instructions file - it survives new chats.
- Checkpoints (`chat.checkpoints.enabled`) undo file edits but **not** terminal side effects;
  commit before a long run.

## GUI injection (last resort)

Only when the harness exposes no CLI, SDK, or hook:

1. Confirm the agent is idle (no spinner/Stop control) - otherwise the message is queued mid-turn.
2. **Turn the host app's accessibility on before trying to type.** In Electron/Chromium hosts (VS Code,
   Cursor, Slack, Teams) the chat input is missing from the accessibility tree until accessibility is
   enabled: a capture returns only Minimize/Maximize/Close with null bounds, so a scripted "click the
   chat box" has nothing to target. Flip it first (`"editor.accessibilitySupport": "on"` for VS Code,
   `--force-renderer-accessibility` for other Electron apps, `jabswitch -enable` for JetBrains),
   relaunch, and re-capture. Otherwise you are OCR-ing a bitmap and blind-clicking coordinates.
3. Focus the chat input via the accessibility element (see the `computer-use` skill), `type` the
   brief, then `key="return"`.
4. Verify by reading the transcript back (element text if a11y is on, cropped OCR if not) and by
   waiting for a state change, not a fixed sleep.
5. Keep a step budget: GUI injection gives you prose as evidence, so cap retries lower than the
   API path and escalate sooner.

**Read the pending-action row, not the prose.** A stopped vendor agent usually leaves a decision row
above the input (`Keep` / `Undo`, and a `N files changed +X -Y` summary). That row is a better signal
than the last paragraph of text: it tells you the turn ended *with* uncommitted changes, so review or
stash the diff before injecting anything, and treat `Undo` as a real option instead of always driving
forward.
