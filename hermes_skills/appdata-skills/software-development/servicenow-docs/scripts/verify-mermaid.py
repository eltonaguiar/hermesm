#!/usr/bin/env python3
"""Verify Mermaid diagrams actually rendered on a page (file:// or http(s)://).

Usage:
    python3 verify-mermaid.py <url-or-path>

Prereqs (once per machine):
    python3 -m pip install playwright
    python3 -m playwright install chromium

Exit 0 = no syntax-error bubbles found. Exit 1 = errors present.
Always saves a screenshot (mermaid-verify.png) for visual confirmation.

WHY: Mermaid renders its "Syntax error in text" bubble AS an <svg>, so counting
<svg> elements proves nothing. This reads each svg/.mermaid textContent instead.
"""
import sys, asyncio, pathlib
from playwright.async_api import async_playwright


async def run(target: str) -> int:
    url = target if target.startswith(("http://", "https://")) else pathlib.Path(target).resolve().as_uri()
    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True)
        page = await browser.new_page()
        await page.goto(url, wait_until="networkidle")
        await page.wait_for_timeout(5000)  # let DOMContentLoaded converter + mermaid.init finish
        svgs = await page.evaluate("() => document.querySelectorAll('svg').length")
        errs = await page.evaluate(
            "() => { let n=0; document.querySelectorAll('svg,.mermaid').forEach(e=>{ if((e.textContent||'').includes('Syntax error')) n++; }); return n; }"
        )
        await page.screenshot(path="mermaid-verify.png", full_page=True)
        await browser.close()
    print(f"SVG elements: {svgs}")
    print(f"Elements containing 'Syntax error': {errs}")
    print("Screenshot: mermaid-verify.png")
    return 0 if errs == 0 else 1


if __name__ == "__main__":
    if len(sys.argv) != 2:
        print("usage: python3 verify-mermaid.py <url-or-path>")
        sys.exit(2)
    sys.exit(asyncio.run(run(sys.argv[1])))
