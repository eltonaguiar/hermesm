---
name: web-to-api-tools
description: Use when turning websites into APIs or scraped data.
version: 1.0.0
author: Hermes Agent
license: MIT
metadata:
  hermes:
    tags: [scraping, web-to-api, firecrawl, crawl4ai, api-anything, reverse-api-engineer, web2api, browse2api]
    related_skills: [ask4ais, noauth-web-ai-research, scrapling, toby-anycrawl]
---

# Web-to-API tools — pick and run the right one on this host

## When to Use

When the user wants to scrape a site, convert a page or website into Markdown/JSON/API, discover a site's hidden endpoints, generate an API client from browser traffic, or asks which scraping/web-to-API tool works best. Also the reference for what actually runs on this Windows host (measured 2026-12-22 on Windows 11, Node 26.15.0, npm 11.21.3, Python 3.14.9, cargo 1.93.1, uv, **no Docker/Podman**).

## Decision table (measured winner per job)

| Job | Use | Why |
|---|---|---|
| Page → Markdown/JSON, fastest, zero infra | **firecrawl-local** | one static binary, 0.20–0.68 s/page, no browser needed for static pages |
| Richest Markdown / JS-heavy pages | **crawl4ai** | clean Markdown + HTML; 28,104 chars from a GitHub repo page in 5.58 s |
| Discover a site's hidden GET API / data calls | **api-anything** | `capture --outline` lists every request; recon only (GET, no chat POST) |
| Typed API client generated from browser traffic | **reverse-api-engineer** | HAR → typed client; needs an LLM SDK credential for generation |
| Self-hosted multi-site REST/MCP API from YAML recipes | **web2api** | server + OpenAPI work; recipe install fails on Windows (see pitfalls) |
| Record browser traffic → reusable HTTP endpoint | **browse2api** | needs Docker stack; not runnable on this host |
| Browser-only AI chat sites (logged in) | **`browse` CLI** — see `ask4ais` | none of the six scrapers can hold a chat; drive the logged-in tab |

## 1. firecrawl-local (firecrawl/firecrawl) — BEST read-only scraper

```bash
cargo install firecrawl-local          # crates.io; binary ~/.cargo/bin/firecrawl-local.exe
firecrawl-local scrape https://example.com --markdown
firecrawl-local scrape https://github.com/eltonaguiar/TradingCompetitionFrameworks --markdown
firecrawl-local map https://github.com/eltonaguiar/TradingCompetitionFrameworks
firecrawl-local serve                  # local Firecrawl HTTP API on port 3002
firecrawl-local mcp                    # MCP server over stdio
```

Measured (v0.1.1): example.com 0.202 s → 156 chars; GitHub TCF page 0.679 s → 17,777 chars (250 lines); `map` 0.598 s → `{"success":true,"links":[...]}`.

The npm alternative goes to Firecrawl **Cloud**, not local — slower and not free/local:
`npx -y firecrawl-cli@latest scrape https://example.com` → 15.4 s, output starts `Scrape ID: …`.

## 2. crawl4ai (unclecode/crawl4ai) — best Markdown depth

```bash
uv venv c4a_venv --python <python 3.14+>
uv pip install --python c4a_venv/Scripts/python.exe crawl4ai
c4a_venv/Scripts/python.exe -m playwright install chromium --only-shell
```

```python
from crawl4ai import AsyncWebCrawler, BrowserConfig, CrawlerRunConfig, CacheMode
async with AsyncWebCrawler(config=BrowserConfig(headless=True)) as crawler:
    res = await crawler.arun(url=url, config=CrawlerRunConfig(cache_mode=CacheMode.BYPASS))
    # res.success, res.status_code, res.markdown, res.html, res.metadata
```

Measured (v0.9.6): example.com 15.22 s (first run, browser start-up) → 953 chars; GitHub TCF page 5.58 s → 28,104 chars Markdown / 301,016 chars HTML. `playwright install chromium --only-shell` downloaded Chrome Headless Shell 161.0.8219.4 (v1260) in 7.7 s. Without it the first run fails with `Executable doesn't exist at ...chromium_headless_shell-1260\chrome-headless-shell.exe` even if an older shell (1259) is installed.

## 3. api-anything (goodnight000/api-anything) — recon

```bash
npx -y api-anything capture https://example.com --outline
npx -y api-anything inspect <capture-id> 1
```

Measured (v0.8.0): `capture` example.com 10.1 s → `{"capture":"cmxz0yv85","requests":2,"candidates":[{"id":1,"kind":"document","method":"GET","url":"https://example.com/","status":200,"type":"text/html","size":577}]}`; `inspect` 2.9 s → full HTML. HN capture 8.85 s → 7 requests, GET 200 text/html 31,980 B. Read-only discovery: bundled sites include no AI chat sites, non-GET is aborted by default.

## 4. reverse-api-engineer (kalil0321/reverse-api-engineer)

```bash
uv tool install reverse-api-engineer    # 16.6 s
reverse-api-engineer agent --dry-run -p "list the items on the page" -u https://example.com --headless
reverse-api-engineer agent --headless -p "list the items on the page" -u https://example.com --json --no-interactive
```

Measured (v0.18.0): dry-run rc 0 in 1.9 s (checks prompt/url/agent_provider/sdk:claude/node/npx/output_dir; `sdk:claude` warns when `ANTHROPIC_API_KEY` is unset). Real run rc 1 in 21.6 s: `Failed to authenticate: OAuth session expired and could not be refreshed` (default `sdk: claude`). README documents `sdk: opencode` (opencode 2.6.6 is installed), `copilot`, `cursor`, and `hermes` (engineer only). So generation is blocked only on an LLM SDK credential/config.

## 5. web2api (Endogen/web2api) — server works, recipe install breaks on Windows

```bash
git clone --depth 1 https://github.com/Endogen/web2api
uv pip install --python w2a_venv/Scripts/python.exe -e web2api
w2a_venv/Scripts/web2api.exe recipes catalog list
w2a_venv/Scripts/web2api.exe recipes catalog add hackernews --yes
w2a_venv/Scripts/python.exe -m uvicorn web2api.main:app --host 127.0.0.1 --port 8017
```

Measured (v0.7.0): `catalog list` → 9 recipes from `https://github.com/Endogen/web2api-recipes.git` (allenai, brave-search, deepl, hackernews, nvidia, openstreetmap, web-reader, wikipedia, x). `catalog add hackernews --yes` → **`PermissionError: [Errno 13] Permission denied: 'C:\\Users\\zerou\\.web2api\\recipes'`** at `web2api/recipe_store.py:169` in `directory_fd = os.open(recipes_dir, os.O_RDONLY)` (POSIX directory fsync). Server: `/openapi.json` 200 (9,666 B, 15 routes incl. `/{slug}/{endpoint}`, `/health`, `/mcp/tools`, `/api/sites`), `/health` → `{"status":"ok","pool":{...,"ready":true,"total_contexts":5},"cache":{...},"recipes":0}`, `/api/sites` → `[]` in ~8 s. Fix for Windows: patch the dir-fsync for `os.name == "nt"`, or run under WSL/Docker (repo ships Dockerfile + docker-compose.yml).

## 6. browse2api (Aditya8840/browse2api) — needs Docker

Clone only: TypeScript monorepo (`web/`, `extension/`, `be/`, `infra/`), README stack: web :3000, backend API :4000, ARQ worker, Postgres :5432, Redis :6379; `make bootstrap`, `make dev-up`, `make extension-build`. No Docker/Podman on this host → not runnable; not tested beyond clone + README.

## Pitfalls

- **`python` on PATH is the Hermes venv** (no pandas/numpy); use `C:/Users/zerou/AppData/Local/Programs/Python/Python314/python.exe` for pandas work.
- **The default `firecrawl-cli` via npx is the cloud service**, not the local binary — use `firecrawl-local` when the point is free/local.
- **crawl4ai requires the exact Playwright headless-shell version**; run `playwright install chromium --only-shell` inside the same venv before the first crawl.
- **web2api on Windows**: recipe install fails on the POSIX directory fsync; the server itself starts fine.
- **browse2api needs Docker**; do not report it as tested if it never ran.
- **Keep the downloaded data/output in the repo**, not in `AppData/Local/hermes/cache/scratch` (scratch entries can vanish mid-session).
- **Browser-only AI chats are not scrapable by any of these** — drive the real logged-in tab via `browse` (selectors, eval cap, pitfalls in `ask4ais` → "Driving logged-in chat tabs with the opencode browse CLI").

## References

- `references/measured-bakeoff.md` — exact commands and verbatim outputs for every tool, full report of the 2026-12-22 bake-off.
- Committed research: `eltonaguiar/PORTFOLIO_AND_SCREENCONTROL` → `SCRAPING/WEB_TO_API_TOOLS_BAKEOFF_2026-12-22T1900Z.md` (and `SCRAPING/WEBCHAT_TO_API_2026-12-22T1820Z.md` for chat-site access tests).
- Chat UI driving: `ask4ais` skill. Ledger/trading analysis: `class-strategy-review` → `references/top_strategy_simulation.md`.
