# Supervising agent panels inside one editor window

Multiple AI panels can live in one VS Code window at once (Copilot Chat in the secondary sidebar, an
agent extension like Zoo Code / Kilo / Cline in the primary sidebar, another agent CLI in the middle
group). Each is a separate webview with its own composer, and the a11y tree exposes at most some of
them.

## State table — trust these, not the transcript

| Panel | Idle | Running |
|---|---|---|
| **Zoo Code** (primary sidebar) | blue `Start New Task` button + `Type a message...` composer, no spinner | amber `Running` dot + `PID: <n>` line + stop button; blue `Thinking <n>s` while the model reasons |
| **Copilot Chat** (secondary sidebar) | `Completed N steps in ...` banner, empty composer (`Describe what to build`), a pending `N files changed` + Keep/Undo row | blue `Thinking` / `Evaluating` / `Reasoning` spinner next to the latest step |
| any of them, scrolled back | stale timestamps (`3:28 PM` when it is 5:20 PM) — **indistinguishable from idle** | same |

Two extra tells: a step counter that has stopped moving (`0/16` for minutes) with a live spinner means
the *model* is reasoning, not that the command finished; and a pending `Keep`/`Undo` is a diff the panel
is holding, not a stall.

**The composer's own send button outranks every prose tell.** A **filled square inside a circle (stop)**
means the agent is running — clicking it would interrupt the work. A **bare arrow (send)** means it will
accept input, which is the only state worth typing into. Spinner words (`Thinking`, `Writing response`,
`Delegating work`, `Running command`) and step counters trail that icon by seconds: use them to confirm
an icon reading, never to make one.

## Nudge recipe (the only sequence that reliably lands)

1. `list_windows` → find the window **by title** each run. PIDs and window ids change constantly (three
different PIDs within an hour) — never carry one forward.
2. `capture mode=vision` against that pid/window_id and read the state of **each** panel.
3. For each idle panel: `click coordinate=<composer>` with **`delivery_mode="foreground"`** — and add
   **`bring_to_front=True`** whenever any other window can overlap that point at the moment of the click.
   A coordinate click is delivered to whatever window is TOPMOST at those pixels, not to the window you
   captured; with the Hermes window covering the right-hand sidebar, a foreground click whose verdict read
   "delivered" was consumed by the overlapping app, the captured editor never took focus, and the following
   `type` landed in whichever panel already had it. `bring_to_front` invokes the focus tool first, which is
   what makes the click reach the intended window.
4. **Re-derive the click point from the capture you just took.** The composer moves up as the transcript
   grows, so a coordinate that worked two turns ago now lands in the transcript — or in a neighbouring
   panel. Never reuse a remembered composer position across turns.
5. `type` the message **in a separate call**, `capture` to verify it sits in THAT panel's box, then send — `key return`
   where the panel advertises Enter-to-send, the right-hand send arrow where it does not.

   **Never add `capture_after` to the focusing click in step 3.** The follow-up capture hands focus back to the default
   editor group, so the `type` is delivered to the MIDDLE panel's composer rather than the one you aimed at — with
   identical coordinates, and with every call reporting `Typed N chars` and `unverifiable`. This single flag accounted
   for a whole session of messages being queued to the wrong agent. Click (no capture) → type (no capture) → capture to
   verify, as three separate calls.
6. If the text landed in the wrong panel: `key ctrl+a`, `key delete`, stop. Do not Enter.

**A sent message is confirmed by the transcript, not by an empty composer.** While the panel is busy,
clicking its send arrow can be a silent no-op and the text simply stays in the box. Send with `key return`,
then look for the harness's own echo of the message: VS Code renders a queued turn as a **`Steering`**
block (Copilot) or under **`Queued Messages`** (Zoo Code / Cline). Only that, or the message appearing as a
user turn, proves it landed.

### Click geometry, measured

| Panel | Input row | What a miss actually does |
|---|---|---|
| **Kilo Code** (`Agent Manager` tab) | `Type a message. @ to mention files...`, one line **above** `Orchestrator | <model>` | clicking the orchestrator row opens the **model dropdown**; clicking the right-hand end of the input row hits the send/model icon cluster and types nowhere |
| **Zoo Code** (primary sidebar) | `Type a message...` at the panel foot | lands in the transcript |
| **Copilot Chat** (secondary sidebar) | `Describe what to build`, with an `Agent | <model> | High · Max 1M` chip row beneath | opens the model picker |

**The sidebar can hold TWO composers; only the lower one starts work.** Copilot Chat renders a top-of-panel input that
steers the turn already running (it may pre-fill a suggestion chip such as `proceed` or `go go go`) and the real task
composer at the panel foot labelled `Describe what to build`. They are both wide text fields in the same column, roughly
570 px apart, so a y-value read off the wrong one types into steering while the agent stays idle. Before aiming, confirm
which label sits beside the field that starts a NEW turn and target that; treat any input above the transcript as
steering-only. Free keybindings beat clicking here: the middle `Agent Manager` composer focuses on **`Ctrl+Shift+M`**
(its placeholder advertises it), which is far more reliable than hunting for its field.

Click **inside the text field, left of centre**; the right-hand end of that row belongs to the icons. If a
model dropdown opens, press `Escape` and nothing else — never arrow-key or `Enter` inside it, because the
selection commits a model change on the user. Identify each panel by its **tab label**, not its position:
the same window rearranges between sessions (an agent that lived in the middle column moved to a sidebar
while a terminal took its place).

A foreground click briefly raises the window. That is the cost of correctness in a webview; a
background click that reports `unverifiable` and silently leaves focus elsewhere costs more.

## What to send

- **Answer the deferral.** A stopped panel usually left a specific decision — push approval for named
  branches, a file it refuses to commit because it carries other authors' work, a line number to make
  canonical. Replying with those decisions restarted one panel from 0/16 to 2/8, after which it
  corrected an incorrect claim rather than stalling again. Bare "continue" produces another plan-only
  turn.
- **Name the next block, not the whole mission.** "do block 31/33/34 then the rest through 50, commit
  each block before starting the next" produced eight todos collapsed into one coherent unit of work.
- **Queue where the UI offers it.** If the panel renders your message as *queued* while it is running
  and processes it after the current block, send it — that is the harness's own affordance. With no
  such affordance, wait for idle; mid-turn injection derails the run.
- **Never click `Keep` / `Undo` / `Run` / `Deny`.** Approvals and file-read grants belong to the user.
  Report the pending approval instead — a watcher that auto-approves can approve an edit nobody read.
  Note that `Undo` after a commit reverts committed work, so it is not a safe default either way.

## Keeping panels alive with a scheduled job

A cron job every ~10 minutes, with reasoning in the prompt (not a fixed "continue" string):

1. find the window by title;
2. capture and classify every panel with the table above;
3. nudge only idle ones, using the recipe;
4. respond `[SILENT]` when everything is running;
5. report only what needs a human: a blocked approval, input that refuses to land, or a panel idle for
   three consecutive ticks.

This is state-aware and is NOT the banned "timer that types continue": it can decline to act, and it
demonstrates that by producing nothing.

## Failure modes seen

| Symptom | Cause |
|---|---|
| text appears in the middle/wrong panel | background click did not move focus; type went to the previous focus owner |
| foreground click reports "delivered" but the panel never takes focus | the click was posted to an OVERLAPPING window that was topmost at those pixels — retry with `bring_to_front=True` |
| click lands in the transcript / a neighbouring panel | composer position was remembered from an earlier turn; it moves as the transcript grows — re-derive it from a fresh capture |
| sender arrow click does nothing while the panel is busy | busy panels ignore the arrow; send with `return` and confirm the `Steering` / `Queued Messages` echo |
| click reports success, nothing changes | coordinate passed in native pixels while `coordinate=` expects capture pixels |
| keystroke does nothing after a click | element indices came from a snapshot a different-mode capture invalidated (`snapshot_id_required`) — re-capture, then act |
| "idle" panel resumes work by itself | the transcript was scrolled back; the composer/spinner was the truth |
| `typed N chars` reported, but the box still shows its placeholder | the click missed the text field (right-hand icon cluster, or the wrong row) — aim left of centre, and never press `return` without seeing the text in that box |
| a model dropdown appeared where the composer should be | the click landed on the orchestrator/model chip one line under the input — `Escape` out, re-aim at the field, and check the model row still names the model the user chose |
| `list_windows` has no VS Code/Code window at all, and pid/window_id captures return 0x0 with only chrome elements or nothing | the Electron window is MINIMIZED (IsIconic=true) — ShowWindow(hwnd, 9=SW_RESTORE) + SetForegroundWindow on `MainWindowHandle`, then capture by pid/window_id again. Restoring can also change the window size mid-session (measured 1358x718 → 1920x1032), so re-capture and re-measure every composer before clicking |
| background click refused with `background_occluded` (target class `Chrome_WidgetWin_1`) | another window overlaps that screen point; re-issue the SAME point with `delivery_mode="foreground"` — background synthetic injection cannot reach an occluded Electron surface |
| text lands in the middle panel no matter which composer was clicked | the focusing click carried `capture_after`, whose capture returns focus to the default editor group — re-click with no `capture_after`, then type in a separate call |
| message arrives cut off mid-sentence | the foreground changed mid-`type` (`foreground_lost: ... after N of M text units were read`); only the prefix was sent and nothing retries the tail — keep messages under ~400 chars and put the id/path/command early |
| a `Do you want to undo your last edit?` dialog appears over the panel | a click landed on the panel behind it; `Yes` is focused by default and would discard the agent's uncommitted work — press `Escape`, then confirm the `N files changed` row is still there |
| `key return` leaves the text sitting in the box | that composer maps Enter to a newline (the Copilot task composer does); click its right-hand send arrow instead, then confirm the `Steering` / `Queued Messages` echo |

## Measured layout lessons (three-agent window, one pane per agent)

- **Measured once, re-derive each run:** primary sidebar = Zoo Code (left), middle editor group = a
  browser preview + agent terminal (NOT a chat composer), secondary sidebar = Copilot Chat (right);
  vertical dividers landed at x≈493 and x≈793 of a 1358-px capture. Panel positions rearrange between
  sessions — always identify by tab label.
- **A tab in the AX tree may not be rendered.** This window listed `TabItem '✓ Agent Manager'
  [344,31,162,31]` while that strip showed only dark pixels; clicking it by element or pixel changed
  nothing. Kilo Code's surface was actually reached by clicking the **`Kilo Code` activity tab** in the
  primary sidebar's own tab row (top row of the window, ~y 47). Check pixels before trusting a tab.
- **Kilo Code composer, once open:** `Type a message, @ to mention files... (Enter to send,
  Shift+Enter for new line)`, with `Code | PAID-DEEPSEEK-FLASH` chips one row below and
  `New Session | New Worktree | Move to Worktree` above it. Click ~x 180, high in the field; the chips
  row is a model selector.
- **`key return` needs `delivery_mode="foreground"`** in this window: background keystroke delivery is
  refused (`code:"background_unavailable"`, target class Chrome_WidgetWin_1). Background `type` can
  land fine — keystrokes cannot.
- **A sent message can coexist with the same text still in the composer.** Copilot rendered the message
  as a transcript bubble while the draft stayed in the box; only a second click-inside + foreground
  `return` cleared the box to its placeholder. Proof of a send = bubble in the transcript AND the
  composer back to its placeholder.
- **Error toasts overlay the composer's right end** (`The terminal process "/bin/bash" terminated with
  exit code: 1` + `Open Help`). The toast's ✕ only dismisses a notification and is safe to click; it
  reveals the send/stop icon underneath. Never click `Open Help`.
- **A parked Copilot queue is real:** the message renders as a user turn but no spinner/Thinking line
  appears and the composer right end shows the send arrow — one short imperative follow-up (or a
  re-sent draft) is what restarts the loop.
- **Zoo Code's stop button sits at the panel's bottom-right** (blue circle, white square), NOT beside
  the composer input; a completed turn shows `Zoo wants to mark this as completed... confirm to return
  the result to the parent task`, but that prompt can be transient — this window's Zoo picked up the
  next block on its own within ~2 minutes. Re-capture before messaging a "finished" Zoo panel.
