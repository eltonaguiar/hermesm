# Idle-tab CPU: profile paths, pref shape, extension facts

For the "Idle tabs, CPU and hibernation extensions" section of SKILL.md.

## Profiles

| app | profile dir |
|---|---|
| BrowserOS neo | `%LOCALAPPDATA%\BrowserOS\User Data\Default` |
| BrowserClaw | `%LOCALAPPDATA%\BrowserClaw\User Data\Default` |

`Preferences` is JSON, ~60-75 KB. Back it up before editing; the browser rewrites it from memory on graceful
exit, so an edit made while the browser is running is **reverted, not deferred** — the file reads `null` for
`performance_tuning` again after the next restart. Treat every hand edit as throwaway and prefer the settings
UI (below).

## Preferred route: the settings page (the browser persists it for you)

1. `tabs {action:"new", url:"chrome://settings/performance"}`, wait ~4 s.
2. Deep-walk the shadow roots to the toggle (settings pages nest several levels):

```js
function deep(root, tag, out=[], d=0){if(!root||d>8) return out;
  for(const el of root.querySelectorAll('*')){ if(el.tagName===tag) out.push(el);
    if(el.shadowRoot) deep(el.shadowRoot, tag, out, d+1); } return out; }
const t = deep(document.querySelector('settings-ui').shadowRoot, 'SETTINGS-TOGGLE-BUTTON')
  .find(x => (x.pref||{}).key === 'performance_tuning.high_efficiency_mode.state');
return t.checked + ' ' + JSON.stringify(t.pref.value);
```

3. `t.getBoundingClientRect()` → centre → `act {kind:"click_at", x, y}` (verified working; the same gesture is
   ignored on `chrome://extensions`, see below).
4. Re-read: expect `checked=true` and `pref.value=2`. Disk `Preferences` still shows the old value until the
   browser next commits/exits — the in-page pref object is the live truth, so verify there and say that.

## Pref shape that turns on Memory Saver

```json
"performance_tuning": {
  "high_efficiency_mode": { "state": 1, "aggressiveness": 2 },
  "tab_discarding": {}
}
```

`state`: observed mapping on the BrowserClaw profile is **0 = off, 2 = on (aggressive)**; the toggle
reported `checked=true` with `pref.value=2` immediately after a real click. Do not trust a remembered
1/2 mapping — read the `checked` boolean of the toggle as the truth and treat the integer as opaque.
`aggressiveness`: 1 = moderate, 2 = aggressive. Related keys present in
this build: `performance_tuning.tab_discarding.exceptions`, `…exceptions_with_time`.

**Identify which browser the MCP endpoint drives before comparing disk state.** One `:9010` endpoint
serves one browser, and a prefs file that still reads `null` after you toggled is only meaningful if
you know which profile you touched. Fingerprint it with an extension record you already identified
(`chrome://extensions` listing Tab Hibernator ⇒ BrowserClaw), then compare that profile only. A
*different* browser that restarted on its own says nothing about your toggle and will legitimately
still read `null`.

Verify the key names against the build instead of trusting memory: `chrome.dll` (under
`BrowserOS\Application\<version>\`) contains the literal pref strings — search the bytes for
`high_efficiency_mode` and read the surrounding ASCII.

Python write pattern: read JSON → `setdefault` the three keys → write to `Preferences.tmp` → `os.replace`
(atomic) → re-read and print the block back. Never write partially.

## The hibernation extensions seen here

| extension | id | where | manifest |
|---|---|---|---|
| Tab Hibernation | `nplgpmglcnpmoohfpcgeifldcgdmndkj` | BrowserOS neo | MV3, popup only, no `background`, no `alarms` |
| Tab Hibernator | `lnaddomkebjfoilkcpjkfnjbanhefbhn` | BrowserClaw | MV3, popup only, no `background`, no `alarms` |

Both store settings under `chrome.storage.local` (`hibernationDuration`, `inactivityTimeout`,
`whitelistDomains`) in `<profile>\Local Extension Settings\<id>\` — a LevelDB, not plain JSON. Reading it
directly is not worth the effort: the settings are meaningless while the extension has no background worker,
because nothing polls them.

## Removing an extension from these profiles

The installed-extension records do **not** live in `Preferences`: they are under
`<profile>\Secure Preferences` → `extensions.settings.<id>`. Read that object before touching anything —
`location: 1` with `from_webstore: true` means an ordinary user install (removable), whereas a policy or
external install carries a different `location` and will come back on the next launch no matter what you delete.

**`chrome://extensions` will not remove an extension from agent input.** Both a scripted
`el.click()` on `#removeButton` inside the shadow tree and a neo `act {"kind":"click_at"}` (real CDP mouse
event, which is what makes clicks trusted elsewhere) are accepted and then do nothing: no confirm dialog,
no change in the item list. The page requires a genuine foreground user gesture for that button. Treat the
`ok` as meaningless here and do not loop on it.

Removal therefore has to happen at the prefs level while the browser is **closed** (a running Chromium
rewrites both pref files on graceful exit). The shape is: delete `<profile>\Extensions\<id>`, remove
`extensions.settings.<id>` from `Secure Preferences`, keep a timestamped backup of the file first, run only
when no browser process holds the profile. Confirm afterwards by re-reading `Secure Preferences` and the
`Extensions` dir — not by re-opening the extensions page, which will happily render a stale list.

This path was staged and dry-run-verified on the two ids above but not yet run end-to-end on a live profile;
say so when reporting it, and never claim the extension is gone before the file check passes. In practice the
browser's own Memory Saver (above) is the fix that matters — the inert extension is redundant, not harmful.
When the user deletes them by hand, verify rather than assume: `Secure Preferences` must have no
`extensions.settings.<id>` entry **and** `<profile>\Extensions\<id>` must be gone, in every profile, before
reporting removal.

## Diagnosing "something is eating CPU" quickly

1. `psutil.process_iter` with `cpu_percent(interval=1.0)` twice, ~1 s apart — the first pass reads 0.0 for
everything, the second is real.
2. For the top hog print `cmdline()` and `create_time()`: a research/backtest process and a browser renderer
look identical in a bare name column. A one-core 90% `python.exe` with `--budget-s` in its command line is a
job someone launched, not a leak.
3. Check `IDLE_PRIORITY_CLASS` and `OMP_NUM_THREADS` only *after* identifying the process — a guarded job can
still pin one core by design, and that is not the incident.
4. `nvidia-smi --query-gpu=utilization.gpu,memory.used,power.draw --format=csv,noheader` separates GPU work
from CPU work in one line; idle is a few watts.
