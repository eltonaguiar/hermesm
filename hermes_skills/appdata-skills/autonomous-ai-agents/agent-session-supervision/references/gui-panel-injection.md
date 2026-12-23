# Injecting prompts into editor chat panels

## When to use

When a chat panel inside an editor (VS Code Copilot Chat, Kilo Code, Zoo Code, Cline) has to be driven
because it exposes no CLI or SDK continuation: you need to know whether it is running or finished, where
the text field actually is, and whether the message landed.

Depth for the GUI-injection rung: how to read a panel's state, where the text field actually is, and how
to tell a failed injection from a successful one. The numbers below come from a maximized VS Code window
(~1455x818 logical px) with three panels side by side; **treat them as proportions and re-measure from the
current capture**, never as constants.

## One driver per window

Two drivers (a scheduled watcher plus a person, or two agent sessions) produce two cursors, focus that
jumps between webviews, and clicks that land on a control nobody aimed at. Before injecting by hand:

1. Pause the watcher job; note `paused_at`.
2. Capture, inject, capture to confirm.
3. Resume the job; note the new `next_run_at`.

If a mis-click happens anyway, compare the job's `last_run_at` with your own click time before blaming the
coordinate - an 8-second overlap explains more mis-clicks than a 20 px aim error.

## State test (first question, every run)

| What you see on the send button | State | Action |
|---|---|---|
| filled square inside a circle, or a live spinner, or `Working... Ns` / `Writing response` / `Delegating work` | running | do nothing |
| bare arrow (send), no spinner, no step activity | sendable | candidate - but check the todo counter first |
| full todo counter (`Todos (4/4)`) plus arrow | finished | issue a new objective, not "continue" |
| text in the box that will not submit | unknown focus | `ctrl+a`, `delete`; if the text survives, the chat is BLOCKED |

A scrolled transcript is never evidence: stale timestamps look exactly like idleness.

## Where the field is, per panel

| Panel | Field location | Traps |
|---|---|---|
| VS Code Copilot Chat | the placeholder row (`Describe what to build`), **above** the `+ Agent | <model>` chip row | the `N files changed` list above it expands and pushes the field down ~65 px; each file row opens a diff when clicked |
| Kilo Code (`Agent Manager` tab) | placeholder `Type a message. @ to mention files...`, one line above the `Orchestrator | <model>` row | clicking the orchestrator row opens a model dropdown; a `New Session` divider marks an ended session |
| Zoo Code (primary sidebar) | bottom of the sidebar | `Start New Task` + empty box is the idle marker; `Run` / `Deny` prompts sit directly above the field |

Copilot Chat shows **two text rows**, which is what makes it easy to aim at the wrong one: a steering /
quick-action row near the top of the conversation (`GO GO GO` sits there) and the real composer at the very
bottom (`Describe what to build`). Aim at the bottom one. The conversation body between them is clickable and
opens the undo dialog.

Universal: the right-hand end of that row holds the mic and the send control **30-40 px apart**. Treat the
last ~100 px as forbidden - the mic starts dictation immediately and looks like a successful click.

## Delivery recipe

1. `list_windows` and resolve the editor by title (pids churn hourly).
2. Capture `mode=vision` and read the field's y from the placeholder text in THAT frame.
3. **Try the focus keybinding printed in the placeholder first** (`Ctrl Shift M to type`, and whatever else the
   hint advertises). It seats focus deterministically; a click can report success and move nothing. Otherwise
   foreground-click inside the field, **left of centre**.
4. Type a decision-shaped message (never a bare "continue").
5. Capture and confirm the text is visible in that agent's own box. Placeholder still showing = the click
   missed; retry once with a corrected coordinate.
6. Click inside the field again to re-seat the caret, then press `Enter`.
7. Wait ~20 s, capture, confirm a bubble appeared in the transcript plus a spinner or stop icon.

## Failure signatures

| Symptom | Cause |
|---|---|
| "typed N chars" but the box is empty and no bubble appears | click never moved DOM focus; the keystrokes went to the previously focused panel |
| the same draft keeps reappearing after `Enter` | field has no focus; often a pending change set (`N files changed` with `Keep`/`Undo`) is blocking the composer |
| a diff tab opens instead of text appearing | you clicked a row of the expanded changed-files list |
| a model dropdown appears | you clicked the orchestrator/model chip row |
| dictation starts, or nothing happens at the far right | you hit the mic or missed the send control |
| a `Do you want to undo your last edit?` dialog appears with `Yes` pre-focused | you clicked the conversation body or a change row, not the composer - press `Escape`; `Yes` discards uncommitted work and is never yours to click |
| `Enter` with a focus ring on `Undo` reverts edits | a toolbar button held focus; never blind-Enter while a control is ringed |

## Driver mechanics (cua `computer_use` on Windows VS Code)

- **`coordinate=` is SCREENSHOT space, not native space.** The driver scales screenshot -> native by
  ~1.32x (1455x818 screenshot -> 1920x1080 desktop). Element `bounds` in the SOM elements JSON are
  already NATIVE, so never copy a bounds value into `coordinate=` - it gets scaled again and lands
  below the window (a click "posted at y=1364" in a 1080-tall window is this bug). Convert: native y /
  1.32, or read y straight off the screenshot.
- **Background text input is refused for VS Code's window class** (`Chrome_WidgetWin_1`): `type` and
  `key` fail with `background_unavailable` and must be re-issued with `delivery_mode='foreground'`.
  Clicks DO work in background mode. The refusal is verbatim proof the characters were never sent -
  not a failed focus.
- **`double_click` cannot be issued by coordinate in this driver build.** It refuses `coordinate` with "unknown
  argument button" and its own accepted `x`/`y` are not parameters of the wrapper tool, so no double-click is
  reachable. Issue **two sequential single clicks** at the same point instead; both report normally and the
  effect is identical.
- **Element-index clicks may demand a `snapshot_id`.** Bare `element` works right after a SOM capture
  but later in the session is refused with `snapshot_id_required`; fall back to a screenshot-space
  `coordinate` computed from the tab/row position.

## Kilo/Zoo/Command Code sidebar-tab layout

Newer builds put these agents in **activity-bar sidebar tabs** (Zoo Code, Kilo Code, Command Code),
not in the editor area: only the ACTIVE tab's panel is visible, and each agent's composer lives at the
bottom of its own panel - switch tabs to read a hidden agent's state, then switch back to keep the
last-driven panel in view. Kilo's composer reads `Type a message, @ to mention files...`; Zoo's reads
`Type a message...` with `Run`/`Deny` above it while running.

The editor-area pane with an ad banner above a box reading `Enter a coding task or / for commands` is
NOT one of these agents' composers - type there and the message goes nowhere. Treat it as off-limits
and locate each agent by its tab label instead.

## Blocked composer

`ctrl+a` + `delete` returning an unchanged draft means the field is not receiving input at all. The usual
cause is an unresolved change set: the panel is waiting for the user to choose `Keep` or `Undo`. That is a
user decision - report it with the file count and stop. Do not click either button to "unblock" the agent.
