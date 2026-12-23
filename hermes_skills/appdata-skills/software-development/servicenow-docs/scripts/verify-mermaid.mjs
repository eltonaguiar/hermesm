// Verify Mermaid actually RENDERS (not just that an <svg> exists).
// Mermaid draws its "Syntax error in text" bubble as an <svg> too, so SVG
// count alone is meaningless. This checks textContent for the error string
// and saves a screenshot for visual confirmation.
//
// Usage:
//   node verify-mermaid.mjs <url-or-file-path> [screenshot.png]
// Requires: npm i -D playwright && npx playwright install chromium
//
// Exit code 0 = no syntax errors found. Non-zero = errors (or page failed).

import { chromium } from 'playwright';
import path from 'node:path';
import { pathToFileURL } from 'node:url';

const target = process.argv[2];
const shot = process.argv[3] || 'mermaid-check.png';
if (!target) {
  console.error('Usage: node verify-mermaid.mjs <url-or-file-path> [screenshot.png]');
  process.exit(2);
}
const url = /^https?:\/\//.test(target) ? target : pathToFileURL(path.resolve(target)).href;

const browser = await chromium.launch({ headless: true });
const page = await browser.newPage();
await page.goto(url, { waitUntil: 'networkidle' });
// Give Mermaid a moment to finish async render after our converter runs.
await page.waitForTimeout(6000);

const result = await page.evaluate(() => {
  let errEls = 0;
  document.querySelectorAll('svg, .mermaid').forEach((e) => {
    if ((e.textContent || '').includes('Syntax error')) errEls++;
  });
  return {
    svgCount: document.querySelectorAll('svg').length,
    mermaidDivs: document.querySelectorAll('.mermaid').length,
    syntaxErrorEls: errEls,
    leftoverFences: document.querySelectorAll('pre code.language-mermaid').length,
  };
});

await page.screenshot({ path: shot, fullPage: false });
await browser.close();

console.log(JSON.stringify({ url, ...result, screenshot: shot }, null, 2));
if (result.syntaxErrorEls > 0 || result.leftoverFences > 0) {
  console.error('FAIL: diagrams did not render cleanly.');
  process.exit(1);
}
console.log('PASS: no Mermaid syntax errors, no leftover code fences.');
