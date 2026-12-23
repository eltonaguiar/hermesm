# Panel send safety (cop_send.py / panel_poke.py)

## The failure this prevents

A keeper loop re-ran `cop_send.py` every ~420s. Each run typed a queue prompt, then
failed its own verification (`CDPError: text did not land in the Copilot editor`),
and the next run typed the SAME prompt again at the cursor. The editor filled with
interleaved garbage that corrupted text the user was typing:

```
STEP 2 (actionlint). Run exactly this and paste the output verbatim: actionlint -oneline .giSTEP 2 (actionlint)...
```

Three independent guards now exist; keep all three.

## 1. Never retype after a failed verification

Default `--max-attempts 1`, hard-capped at 2. A failed verification fails the ITEM
and continues to the next one; it does not re-type. A second attempt (opt-in) must
re-check `already_present` first and is refused when the editor is non-empty with a
partial match.

## 2. Dedupe by WORDS, never by character similarity

`already_present(editor_text, prompt)` normalises whitespace and compares token
lists. Character-level `difflib` is wrong here and was a real bug: the queue prompts
are near-identical (`STEP 2 ... actionlint ... ci.yml` vs `STEP 3 ... inventory ...`)
and score ~0.99 on characters, so a fuzzy threshold reports a QUEUED prompt as
already sent and silently skips it - losing work, which is worse than a duplicate.

True when:
1. normalised prompt is a contiguous substring, or
2. its token list appears contiguously (same words, different spacing), or
3. a TRUNCATED COPY is present: >=90% of its tokens in order as an exact prefix
   (the real damage shape - every retry was cut off mid-token, so no full copy
   exists anywhere).

One-token difference (step number, filename) means DIFFERENT prompt.

## 3. Single-instance lock

`<queue>.lock` created with `O_CREAT|O_EXCL` holding pid + timestamp + random token.
Fresh lock (< 30 min) -> exit 0, type nothing. Stale -> log and take over. Release in
`finally`, and only if the token still matches (so one instance cannot delete
another's lock).

## 4. A non-empty composer belongs to the human — and a GROWING draft proves it

Before any automated send, read the composer. If it holds text, **skip: do not clear it, do not append,
do not overwrite.** The obvious case is the user mid-sentence. The non-obvious case is that the app keeps
the text as a **draft after a send**, so a leftover copy of an already-sent message is indistinguishable
from a new one by content alone — you cannot read intent off the composer.

**A draft whose length increases between two reads is the one unambiguous signal.** Measure twice; growth
means a human is actively typing right now. In one session a draft went 33 → 87 → 190 characters across
successive probes while a keeper was waiting to fire; every one of those ticks correctly no-opped.

Treat `skip because the composer is non-empty` as a **successful** exit code, not a failure. A keeper that
retries on it will eventually overwrite someone's message.

## 5. Kilo Code panel — verified selectors and send recipe

The composer is a plain `textarea`, but select it by class, not by being the first textarea on the page:

```js
document.querySelector('iframe').contentDocument
  .querySelectorAll('textarea.prompt-input')      // .prompt-input--keycaps in current builds
```

Identify the panel from its boot globals rather than any visible label (`KILO_TOP_BAR`, `KILO_SETTINGS`,
the `kilocode.kilo-code-*` extension path in a `<script>`). Model names in the footer change mid-session
and will mis-identify the panel.

React-controlled: a plain `.value =` is ignored. Use the native setter plus an `input` event, then submit
with a real key event:

```python
setter = "Object.getOwnPropertyDescriptor(window.HTMLTextAreaElement.prototype,'value').set"
# ... setter.call(ta, text); ta.dispatchEvent(new Event('input',{bubbles:true})); ta.focus();
```
```python
cdp("Input.dispatchKeyEvent", type="keyDown", windowsVirtualKeyCode=13, nativeVirtualKeyCode=13,
    key="Enter", code="Enter", text="\r", unmodifiedText="\r")
cdp("Input.dispatchKeyEvent", type="keyUp", windowsVirtualKeyCode=13, key="Enter", code="Enter")
```

**Verify by the composer, never by the return value:** read `ta.value.length` before and after. A successful
send reads `SET:<n>` then `0`, and the panel flips to `running`. Measured working: `SET:300` → `draftLen=0`
→ `running=True`.

Reading state: `/Thinking|Cancel \(Alt\+Backspace\)|Running commands/` in the body means busy. Buttons are
unreliable — a hidden zero-width control reads as busy, and transcript length is noise (the DOM is
virtualised and shrinks while the agent works).

## 6. Keeper design — queue, ledger, rotation

A keeper that only replays one fixed prompt stalls the agent the moment that prompt is done. Structure it
as three files beside the script:

| file | role |
|---|---|
| `<queue>.json` | ordered bounded tasks, `{"kilo": ["...", "..."]}` |
| `<queue>.sent.json` | ledger of delivered tasks, so none is sent twice |
| `<updates>.json` + index | rotation of status prompts, used once the queue drains |

Order of checks, every tick: **CDP alive → panel idle → composer empty → pop task → send → verify →
record**. Skip on the first failing check and exit 0.

Update prompts must be **excluded from the sent-ledger** — they are meant to repeat — while bounded tasks
must be recorded, or the keeper re-delivers the same work forever. Rotate by a persisted index so the
sequence survives a restart.

Write each bounded task as **one command and one artifact**. An open-ended prompt returns a paragraph; a
bounded step returns something checkable. Add a capture clause for spillover (*"if this reveals further
work, append it to your todo list rather than doing it now"*) so narrow steps stay narrow.

## Operating rules

- Never launch a `while true` keeper loop around a direct-to-editor sender. One shot
  per dispatch; let the dispatcher decide whether to try again.
- Before killing a suspected spammer, find the loop's parent shell and kill the
  tree: `Get-CimInstance Win32_Process | Where-Object { $_.CommandLine -match 'while true' }`,
  then `Stop-Process -Id <pid> -Force`. `taskkill /PID` fails under git-bash because
  MSYS rewrites the argument; `cmd //c` opens a shell instead. Use PowerShell.
- Rename queue files to `.disabled` so a relaunch has nothing to send.
- Verify a fix by watching the sender's log across a FULL interval: a loop with a
  420s period that has not logged a new tick in 90s is not proven dead.
