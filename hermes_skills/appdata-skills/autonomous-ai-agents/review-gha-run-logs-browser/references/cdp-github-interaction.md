# CDP GitHub Interaction Patterns

## WebSocket Protocol (port 9240)

```python
import aiohttp, websockets, json, asyncio

async def get_targets():
    async with aiohttp.ClientSession() as s:
        async with s.get('http://127.0.0.1:9240/json/list') as r:
            return await r.json()

targets = await get_targets()
page_target = next(t for t in targets if t['type'] == 'page' and 'github.com' in t.get('url', ''))
ws_url = page_target['webSocketDebuggerUrl']

async with websockets.connect(ws_url) as ws:
    async def cmd(id, method, params=None):
        await ws.send(json.dumps({'id': id, 'method': method, 'params': params or {}}))
        while True:
            resp = json.loads(await ws.recv())
            if 'id' in resp and resp['id'] == id:
                return resp
    
    await cmd(1, 'Runtime.enable')
    
    # Evaluate expression, get return value
    r = await cmd(2, 'Runtime.evaluate', {
        'expression': 'document.readyState',
        'returnByValue': True
    })
    value = r.get('result', {}).get('result', {}).get('value')
```

## GitHub Issue Comment Flow

1. **Find the issue page target** (already open)
2. **Click "Comment" button** to open the form:
   ```python
   await cmd(n, 'Runtime.evaluate', {
       'expression': "(() => { const btn = Array.from(document.querySelectorAll('button')).find(b=>b.textContent.trim()==='Comment'); if (btn) { btn.click(); return true; } return false; })()",
       'returnByValue': True
   })
   ```
3. **Wait for textarea** (dynamic ID, no stable `name`):
   ```python
   await cmd(n, 'Runtime.evaluate', {
       'expression': "!!document.querySelector('textarea')",
       'returnByValue': True
   })
   ```
4. **Fill by ID** (e.g., `_r_1pj_`):
   ```python
   await cmd(n, 'Runtime.evaluate', {
       'expression': f"(() => {{ const ta = document.getElementById('_r_1pj_'); if (ta) {{ ta.value = {json.dumps(text)}; ta.dispatchEvent(new Event('input', {{bubbles: true}})); return true; }} return false; }})()",
       'returnByValue': True
   })
   ```
5. **Click submit "Comment" button** (different from the opener):
   ```python
   await cmd(n, 'Runtime.evaluate', {
       'expression': "(() => { const btn = Array.from(document.querySelectorAll('button')).find(b=>b.textContent.trim()==='Comment' && b.type==='button'); if (btn) { btn.click(); return true; } return false; })()",
       'returnByValue': True
   })
   ```

## GitHub Run Page Status (verified)

- **Run page header** is the truth, not the workflow-list summary
- Read `document.body.innerText` and grep for `Status\nSuccess|Failure` and `Total duration`
- Annotations show `The job has exceeded the maximum execution time of 15m0s` (timeout) vs `The operation was canceled` (manual)
- In-progress runs have no `Total duration` line

## Load State Pitfall

- `wait_for_load_state('networkidle')` **hangs** on GitHub (long-polling)
- Use `wait_until='domcontentloaded'` + `time.sleep(3-5)` instead

## Tab Management

- **Never close `browser.contexts[0]`** — kills all tabs (mail, etc.)
- Create `page = browser.contexts[0].new_page()`
- Close only that page with `page.close()`

## Raw Log Download (no API token needed)

```python
ctx = browser.contexts[0]
# Single job raw log
r = ctx.request.get(f'https://github.com/{owner}/{repo}/commit/{sha}/checks/{job_id}/logs')
# Whole-suite zip
z = ctx.request.get(f'https://github.com/{owner}/{repo}/suites/{suite_id}/logs?attempt=1')
```

Find `job_id`/`suite_id` from run page HTML.

## Workflow Source Read

```python
ctx.request.get(f'https://raw.githubusercontent.com/{owner}/{repo}/main/.github/workflows/{file}.yml')
```

Returns 200 plain text — read exact line numbers of YAML parse errors.

## Key Selectors (GitHub 2026)

- Run page status: search body text for `Status\nSuccess` / `Status\nFailure`
- Run duration: `Total duration\n<time>`
- Job annotations: `[data-testid="run-annotations"]`
- Run list: `a[href*="/actions/runs/"]`
- Comment button (opener): `button:has-text("Comment")`
- Textarea: `textarea[placeholder*="Markdown"]` or by dynamic ID
- Submit button: `button[type="submit"]` or second `Comment` button
