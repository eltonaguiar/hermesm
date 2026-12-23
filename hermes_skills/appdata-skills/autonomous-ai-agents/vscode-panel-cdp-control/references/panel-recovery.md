# Panel recovery and idle truth

## A missing panel target is usually a closed tab

Symptom: `panel_ctl.py state` prints `missing: ['kilo']` while the VS Code page target is
alive. The extension is usually still installed; its editor tab was closed or the webview
target was destroyed by a reload.

Recovery, cheapest first:

1. Enumerate the page DOM for the activity-bar link, not the panel body:

```js
[...document.querySelectorAll('[aria-label],[title]')]
  .filter(e => /kilo code|zoo code/i.test(e.getAttribute('aria-label') || e.title || ''))
  .map(e => ({label:e.getAttribute('aria-label') || e.title, x:e.getBoundingClientRect().x, y:e.getBoundingClientRect().y}))
```

2. Click the Kilo/Zoo activity icon (or an existing tab) via CDP, wait 1–2 s, then run
   `panel_ctl.py state` again. It reopens the existing session; do **not** click
   `New Session` / `Start New Task`.
3. If the page DOM has no such link, inspect `/json` targets and the workbench tab area;
   a page target can exist while the extension view is closed. Only after both fail should
   you consider a window reload.

Reopening the tab is not a restart: it preserves the conversation and the composer.

## `busy=true` is not proof of work

`panel_ctl.py state` can print both `thinking=False` and `busy=true` after a turn has
finished. `busy` is a panel/composer flag; only `thinking` reliably means the model is
running. A keeper that defines `busy = busy or thinking` will never nudge and the panel
will appear idle forever.

For a hand-rolled keeper:

```python
thinking = m.group(1).lower() == "true"   # parse thinking, not busy
```

Treat `thinking=False` as idle unless you can see an actual gate or a human draft; then
respect that condition. Log `nudged=<panels>` and verify the panel's transcript, not the
send return alone.

## Cron tools that look for `panel_ctl.py` in the home dir

A scheduled compiler may search `C:/Users/<user>/panel_ctl.py` and report the driver
absent because the real script lives under the skill's `scripts/` directory. Use an
absolute path in the prompt/script, or install a small home-dir shim that `runpy`'s the
real script. Verify the shim with `python C:/Users/<user>/panel_ctl.py state` before
concluding the driver is missing.

## Read the keeper log, not a peer's summary

A compiler that says "all panels idle, no nudges sent" may be reading a stale
`panel_poke --status` snapshot. The authoritative record is
`cache/scratch/agent_keeper.log` (or the keeper's equivalent), which prints the actual
`kilo=... zoo=... copilot=... nudged=...` line. Check it before re-dispatching or
reporting an idle failure.
