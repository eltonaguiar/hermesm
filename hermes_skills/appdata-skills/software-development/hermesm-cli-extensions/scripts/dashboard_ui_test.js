// Generic UI smoke test for a local dashboard (list -> detail -> tabs -> filters -> pager).
// Run:  npx -y -p playwright@1.49.1 node dashboard_ui_test.js
// Env:  PAGE_URL (default http://127.0.0.1:8787/), SHOT_DIR (default ./ui_shots),
//       ITEM_SEL (default '.card'), BODY_SEL (default '#note-body')
// Prints one JSON blob and exits non-zero when any assertion fails.
const { chromium } = require('playwright');
const fs = require('fs');

const URL = process.env.PAGE_URL || 'http://127.0.0.1:8787/';
const SHOTS = process.env.SHOT_DIR || './ui_shots';
const ITEM = process.env.ITEM_SEL || '.card';
const BODY = process.env.BODY_SEL || '#note-body';

try { fs.mkdirSync(SHOTS, { recursive: true }); } catch (e) {}

(async () => {
  const results = [];
  const ok = (name, pass, detail) => results.push({ name, pass: !!pass, detail: String(detail ?? '') });

  let browser;
  try {
    browser = await chromium.launch({ channel: 'chrome', headless: true });
  } catch (e) {
    browser = await chromium.launch({ headless: true });   // bundled chromium fallback
  }
  const page = await browser.newPage({ viewport: { width: 1400, height: 900 } });
  const errors = [];
  page.on('console', m => { if (m.type() === 'error') errors.push(m.text()); });
  page.on('pageerror', e => errors.push('pageerror: ' + e.message));

  await page.goto(URL, { waitUntil: 'domcontentloaded' });
  await page.waitForSelector(ITEM, { timeout: 30000 });
  const count = await page.locator(ITEM).count();
  ok('list renders items', count > 0, 'count=' + count);

  const stamp = await page.locator(ITEM + ' .when').count();
  ok('items carry a timestamp', stamp > 0, 'with stamp=' + stamp);

  await page.locator(ITEM).first().click();
  await page.waitForFunction(sel => {
    const b = document.querySelector(sel);
    return b && b.textContent && b.textContent.length > 200 && b.textContent !== 'Loading...';
  }, BODY, { timeout: 60000 });
  const len = (await page.locator(BODY).textContent()).length;
  ok('click loads detail', len > 200, 'bodyLen=' + len);
  await page.screenshot({ path: SHOTS + '/01_detail.png' });

  await page.keyboard.press('Escape');
  await page.waitForTimeout(400);
  // NB: never waitForSelector('#modal.hidden') - a hidden element is never 'visible'.
  const closed = await page.evaluate(() => {
    const m = document.querySelector('#note-modal') || document.querySelector('.modal');
    return m ? m.classList.contains('hidden') : true;
  });
  ok('Escape closes detail', closed, 'hidden=' + closed);

  if (await page.locator('#pageSize').count()) {
    await page.selectOption('#pageSize', '50');
    await page.waitForTimeout(400);
    const c50 = await page.locator(ITEM).count();
    ok('page size selector works', c50 === 50, 'count=' + c50);
  }
  if (await page.locator('#pager button').count() > 1) {
    const a = await page.locator(ITEM).first().getAttribute('data-topic');
    await page.locator('#pager button').nth(1).click();
    await page.waitForTimeout(400);
    const b = await page.locator(ITEM).first().getAttribute('data-topic');
    ok('next page changes rows', a !== b, (await page.locator('#pageinfo').textContent()) || '');
  }
  if (await page.locator('#timeFilter').count()) {
    const before = (await page.locator('#status').textContent() || '').trim();
    await page.selectOption('#timeFilter', '1h');
    await page.waitForTimeout(500);
    const after = (await page.locator('#status').textContent() || '').trim();
    ok('time filter applies', after !== before || (await page.locator(ITEM + ' .banner').count()) > 0, before + ' -> ' + after);
  }
  if (await page.locator('#updated').count()) {
    const u = await page.locator('#updated').textContent();
    ok('last-updated stamp shown', /\d{4}-\d{2}-\d{2}/.test(u || ''), u);
  }
  if (await page.locator('#tab-health').count()) {
    await page.click('#tab-health');
    await page.waitForTimeout(3000);
    const h = (await page.locator('#health-out').textContent()) || '';
    ok('health tab populates', h.length > 20, h.slice(0, 120).replace(/\s+/g, ' '));
    await page.screenshot({ path: SHOTS + '/02_health.png' });
  }

  await browser.close();
  const failed = results.filter(r => !r.pass).length;
  console.log(JSON.stringify({ url: URL, results, consoleErrors: errors, failed }, null, 1));
  process.exit(failed ? 1 : 0);
})();
