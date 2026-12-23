---
name: run-ghactions-browser
description: "Trigger GitHub Actions workflow_dispatch via Chrome CDP."
version: 1.0.0
author: Hermes Agent
license: MIT
metadata:
  hermes:
    tags: [github, actions, workflow, dispatch, playwright, browser, cdp]
    category: autonomous-ai-agents
---

# run-ghactions-browser

Trigger GitHub Actions `workflow_dispatch` via the user's authenticated Chrome profile on CDP port 9240. Works when API is rate-limited.

## Prerequisites

- Chrome agent profile running on port 9240
- User logged into GitHub in that profile
- Workflow must have `workflow_dispatch` trigger

## Usage

```python
from playwright.sync_api import sync_playwright

with sync_playwright() as p:
    browser = p.chromium.connect_over_cdp('http://127.0.0.1:9240')
    page = browser.contexts[0].new_page()
    dispatched = []
    page.on('request', lambda req: dispatched.append(req.url) if 'dispatches' in req.url or req.url == 'https://github.com/eltonaguiar/findtorontoevents_antigravity.ca/actions/manual' else None)
    page.goto('https://github.com/OWNER/REPO/actions/workflows/WORKFLOW.yml')
    page.wait_for_load_state('networkidle')

    # 1. Open the dialog with the FIRST 'Run workflow' button
    page.get_by_role('button', name='Run workflow', exact=True).first.click()
    page.wait_for_timeout(1500)

    # 2. The dialog confirm is the 'Run workflow' button that is NEXT TO 'Cancel'
    #    (positioned below the page-header button). Click it by location, not by .last:
    buttons = page.evaluate("""() => {
        const out = [];
        document.querySelectorAll('button').forEach(b => {
            const t = (b.innerText || '').trim();
            if (t === 'Run workflow') {
                const r = b.getBoundingClientRect();
                out.push({x: r.x, y: r.y, w: r.width, h: r.height});
            }
        });
        return out;
    }""")
    # dialog button is the one with the largest y (lowest on screen)
    confirm = max(buttons, key=lambda b: b['y'])
    page.mouse.click(confirm['x'] + confirm['w']/2, confirm['y'] + confirm['h']/2)
    page.wait_for_timeout(4000)

    # 3. VERIFY: the dispatch POST must have fired. The click can silently fail
    #    (hit the header button) and the page URL/body will NOT tell you.
    assert any('dispatches' in u or u.endswith('/actions/manual') for u in dispatched), \
        'no dispatch POST seen - dialog confirm was not clicked'
```

## Key Details

- **There are TWO buttons labelled 'Run workflow' on the page**: the header button (opens the dialog) and the green confirm inside the dialog. `.last.click()` is unreliable — it can hit the header button again and the dispatch never fires, with no error shown.
- **Identify the confirm by position**: after opening the dialog, the confirm is the 'Run workflow' button on the same row as 'Cancel' (largest y). Click via coordinates.
- **Verify by the network POST, never by click success or URL.** Register a `page.on('request')` listener for `dispatches` / `/actions/manual` before clicking; a 200 on that POST is the only proof the run queued.
- Works only for authenticated user with write access.
- If workflow is disabled or lacks `workflow_dispatch`, button won't appear.

## Verified Workflows Triggered (2026-12-04)

- copy-trader-intelligence.yml ✅
- ci-tests.yml ✅
- index-creator-content.yml ✅
- clear-channel-command.yml ✅
- won-pnl-contradiction-backfill.yml ✅
- validation-gates.yml ✅
- deploy-fte-integrations.yml ✅ (run 45906782153, Success, 48s) — needs live 50webs FTP secrets

## Disabled/Not Triggerable

- db-secret-scan.yml (disabled_manually, no Run button)
- mermaid-test-deploy.yml (disabled_manually, page says 'disabled manually')

## Gotchas

- Disabled workflows show a `disabled-workflow-banner`; no Run button exists.
- After triggering, verify by opening the newest run page and reading the header (`Status` / `Success` / `Total duration`), not the run list.
- A run ID pulled from the workflow page right after clicking may be an OLD run — the list may not refresh or the click may have failed. Confirm the new run's `Triggered via` says `Manually triggered` and its commit/created time is now, or just rely on the dispatch POST (see Usage).

## Skill Commands

```bash
# Quick trigger one workflow
python -c "from playwright.sync_api import sync_playwright; ..."
```