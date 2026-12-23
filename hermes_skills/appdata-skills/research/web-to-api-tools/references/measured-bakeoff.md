# Web-to-API tools bake-off — exact commands and verbatim outputs (2026-12-22)

Environment: Windows 11, git-bash, Node v26.15.0, npm 11.21.3, Python 3.14.9 (Hermes venv), uv, cargo 1.93.1; Docker/Podman NOT installed. Tests ran 13:20–14:05 EST (18:20–19:05 UTC) on the zerou host.

Full report committed to `eltonaguiar/PORTFOLIO_AND_SCREENCONTROL` → `SCRAPING/WEB_TO_API_TOOLS_BAKEOFF_2026-12-22T1900Z.md`:
https://raw.githubusercontent.com/eltonaguiar/PORTFOLIO_AND_SCREENCONTROL/main/SCRAPING/WEB_TO_API_TOOLS_BAKEOFF_2026-12-22T1900Z.md

## 1. firecrawl-local (firecrawl/firecrawl) 0.1.1

```bash
cargo install firecrawl-local
firecrawl-local --version          # firecrawl-local 0.1.1
firecrawl-local scrape https://example.com --markdown
firecrawl-local scrape https://github.com/eltonaguiar/TradingCompetitionFrameworks --markdown
firecrawl-local map https://github.com/eltonaguiar/TradingCompetitionFrameworks
```

Binary: `C:\Users\zerou\.cargo\bin\firecrawl-local.exe`, 25,051,648 bytes. CLI subcommands: scrape, crawl, map, search, find-tools, data, login, mcp, init, serve, help.

```
# scrape https://example.com --markdown  (156 chars of Markdown, 1 line)
This domain is for use in documentation examples without needing permission. This is not a service; avoid relying on it for testing and monitoring purposes.

real    0m0.202s
```

```
# scrape https://github.com/eltonaguiar/TradingCompetitionFrameworks --markdown  (17,777 chars, 250 lines)
[Skip to content](https://github.com/eltonaguiar/TradingCompetitionFrameworks#start-of-content)
...
real    0m0.679s
```

```
# map https://github.com/eltonaguiar/TradingCompetitionFrameworks
{"success":true,"links":["https://github.com/",...,"https://github.com/eltonaguiar/TradingCompetitionFrameworks",...]}
real    0m0.598s
```

Cloud alternative (NOT local): `npx -y firecrawl-cli@latest scrape https://example.com` → 15.4 s, output starts `Scrape ID: 01a29eff-d932-74e9-b121-ed2e153be35a`.

## 2. crawl4ai (unclecode/crawl4ai) 0.9.6

```bash
uv venv c4a_venv --python <python 3.14.9>
uv pip install --python c4a_venv/Scripts/python.exe crawl4ai
c4a_venv/Scripts/python.exe -m playwright install chromium --only-shell
```

```
Chrome Headless Shell 161.0.8219.4 (playwright chromium-headless-shell v1260) downloaded to C:\Users\zerou\AppData\Local\ms-playwright\chromium_headless_shell-1260

real    0m7.709s
```

Without the browser: `BrowserType.launch: Executable doesn't exist at C:\Users\zerou\AppData\Local\ms-playwright\chromium_headless_shell-1260\chrome-headless-shell.exe` (an older shell 1259 was installed on the host and is not used).

Script: `AsyncWebCrawler(config=BrowserConfig(headless=True))`, `CrawlerRunConfig(cache_mode=CacheMode.BYPASS)`, `res = await crawler.arun(url=url)`:

```json
{"url": "https://example.com", "success": true, "status_code": 200, "elapsed_s": 15.22, "markdown_len": 953, "html_len": 1989, "title": "Example Domain", "error": null}
{"url": "https://github.com/eltonaguiar/TradingCompetitionFrameworks", "success": true, "status_code": 200, "elapsed_s": 5.58, "markdown_len": 28104, "html_len": 301016, "title": "GitHub - eltonaguiar/TradingCompetitionFrameworks · GitHub", "error": null}
```

The library prints a Crawl4AI Cloud promo banner (hide with `CRAWL4AI_NO_CLOUD_NOTICE=1`).

## 3. api-anything (goodnight000/api-anything) 0.8.0

```bash
npx -y api-anything --version      # 0.8.0
npx -y api-anything capture https://example.com --outline
npx -y api-anything inspect cmxz0yv85 1
npx -y api-anything capture https://news.ycombinator.com --outline
```

```json
{"capture":"cmxz0yv85","finalUrl":"https://example.com/","requests":2,"candidates":[{"id":1,"kind":"document","method":"GET","url":"https://example.com/","status":200,"type":"text/html","size":577}],"next":"the best candidate is the HTML page (server-rendered): api-anything inspect cmxz0yv85 1 to read it, then add <site> <op> --from cmxz0yv85 --pick-request 1 --example k=v with --html '<recipe>' or --embedded '<regex>'"}
real    0m10.118s
```

```json
{"id":1,"request":{"method":"GET","url":"https://example.com/"},"status":200,"type":"text/html; charset=utf-8","data":"<!doctype html><html lang=en>...</html>\n"}
real    0m2.925s
```

```json
{"capture":"cmxz26cvg","finalUrl":"https://news.ycombinator.com/","requests":7,"candidates":[{"id":1,"kind":"document","method":"GET","url":"https://news.ycombinator.com/","status":200,"type":"text/html","size":31980}],...}
real    0m8.854s
```

Prior assessment (COMS note `notes/hermes-deepseek-flash-api-anything-assessment-free-ai-2026-11-29`): 114 bundled sites checked, no AI chat sites, `learn` discovers GET flows, non-GET traffic aborted by default.

## 4. reverse-api-engineer (kalil0321/reverse-api-engineer) 0.18.0

Local clone for reference: `C:\Users\zerou\repos\reverse-api-engineer` @ `328823b`, MIT, 7,421 stars.

```bash
uv tool install reverse-api-engineer
# Installed 1 executable: reverse-api-engineer
# real    0m16.589s

reverse-api-engineer agent --dry-run -p "list the items on the page" -u https://example.com --headless
reverse-api-engineer agent --headless -p "list the items on the page" -u https://example.com --json --no-interactive
```

Dry run (rc 0, real 1.900 s):

```json
{"schema_version": 1, "status": "ok", "run_id": null, "prompt": "list the items on the page", "url": "https://example.com", "mode": "dry-run", "har_path": null, "script_path": null, "usage": {}, "error": null, "error_kind": null, "would_run": {"agent_provider": "chrome-mcp", "sdk": "claude", "model": "claude-sonnet-4-6", "output_dir": "C:\\Users\\zerou\\.reverse-api\\runs", "headless": true}, "checks": [{"name": "prompt", "status": "ok", "message": "26 chars"}, {"name": "url", "status": "ok", "message": "https://example.com"}, {"name": "agent_provider", "status": "ok", "message": "chrome-mcp"}, {"name": "sdk:claude", "status": "warn", "message": "ANTHROPIC_API_KEY not set in env (the SDK may still resolve auth via a config file)"}, {"name": "node", "status": "ok", "message": "v26.15.0"}, {"name": "npx", "status": "ok", "message": "C:\\Program Files\\nodejs\\npx.CMD"}, {"name": "output_dir", "status": "ok", "message": "C:\\Users\\zerou\\.reverse-api\\runs"}]}
```

Real run (rc 1, real 21.568 s):

```
 * rae v0.18.0
 ━ f55d1155ce9d
 sdk    claude | model claude-sonnet-4-6
 task   list the items on the page

 decoding starting...

 ! error: Failed to authenticate: OAuth session expired and could not be
 If an unexpected error occurred, please create an issue at
https://github.com/kalil0321/reverse-api-engineer/issues/new
{"schema_version": 1, "status": "error", "run_id": "f55d1155ce9d", "prompt": "list the items on the page", "url": "https://example.com", "mode": "chrome-mcp", "har_path": null, "script_path": null, "usage": {}, "error": "Failed to authenticate: OAuth session expired and could not be refreshed", "error_kind": "engine_failure"}
```

CLI subcommands: agent, engineer, list, run, show. Supports `sdk: claude` (default), `opencode` (needs OpenCode 2; v2.6.6 installed here), `copilot`, `cursor`, `hermes` (engineer only).

## 5. web2api (Endogen/web2api) 0.7.0

Clone 3 MB; `requires-python >=3.12`; deps fastapi, jinja2, playwright, pydantic, pyyaml, typer, uvicorn[standard], mcp, httpx; ships `docker-compose.yml` + `Dockerfile`.

```bash
uv pip install --python w2a_venv/Scripts/python.exe -e web2api
w2a_venv/Scripts/web2api.exe recipes catalog list
w2a_venv/Scripts/web2api.exe recipes catalog add hackernews --yes
w2a_venv/Scripts/python.exe -m uvicorn web2api.main:app --host 127.0.0.1 --port 8017
```

`catalog list` (9 recipes from `https://github.com/Endogen/web2api-recipes.git`): allenai, brave-search, deepl, hackernews, nvidia, openstreetmap, web-reader, wikipedia, x.

`catalog add hackernews --yes`:

```
PermissionError: [Errno 13] Permission denied: 'C:\\Users\\zerou\\.web2api\\recipes'
```

Raised at `web2api/recipe_store.py:169` in `directory_fd = os.open(recipes_dir, os.O_RDONLY)` (POSIX directory fsync after atomic rename — Windows cannot `os.open()` a directory). After the failed attempt `web2api recipes list` shows: `hackernews: state=disabled, managed, trusted, origin=catalog, source=catalog, metadata=-, ready=-, path=C:\Users\zerou\.web2api\recipes\hackernews` / `error: manifest record exists but recipe directory is missing`.

Server (~8 s to be ready):

```bash
curl -sS -m 10 http://127.0.0.1:8017/openapi.json -o web2api_openapi.json -w 'http=%{http_code} bytes=%{size_download}\n'
# http=200 bytes=9666
curl -sS -m 10 http://127.0.0.1:8017/health
curl -sS -m 10 http://127.0.0.1:8017/api/sites
```

```json
{"status":"ok","pool":{"browser_started":false,"browser_connected":false,"ready":true,"total_contexts":5,"available_contexts":5,"queue_size":0,"total_requests_served":0},"cache":{"enabled":true,"ttl_seconds":30.0,"stale_ttl_seconds":120.0,"max_entries":500,"entries":0,"hits":0,"stale_hits":0,"misses":0,"stores":0,"evictions":0,"refresh_tasks":0},"recipes":0}
```

15 routes in `/openapi.json`: `/`, `/api/recipes/manage`, `/api/recipes/manage/check-updates`, `/api/recipes/manage/disable/{slug}`, `/api/recipes/manage/enable/{slug}`, `/api/recipes/manage/install/{name}`, `/api/recipes/manage/uninstall/{slug}`, `/api/recipes/manage/update/{slug}`, `/api/sites`, `/health`, `/mcp/tools`, `/mcp/tools/{tool_name}`, `/mcp/{filter_type}/{filter_value}/tools`, `/mcp/{filter_type}/{filter_value}/tools/{tool_name}`, `/{slug}/{endpoint}`. `/api/sites` → `[]` (200).

## 6. browse2api (Aditya8840/browse2api) — blocked

Clone 300 KB, TypeScript, layout `web/ extension/ be/ infra/`. README local stack: web :3000, backend API :4000, ARQ worker, Postgres :5432, Redis :6379; `make bootstrap`, `make dev-up`, `make extension-build`. `which docker podman` → nothing, so not runnable here. Last push 2026-03-28, 8 stars.

## 7. Browser-only AI chats (not a scraper job)

Driven with the opencode `browse` CLI against the user's logged-in Chrome (`eltonsmainchrome`): 343-char test message → all three replied (DeepSeek 1,379 chars, Qwen 969, MiMo 2,377); a cross-fed peer-review round was completed with all three. Commands, selectors and pitfalls are in the `ask4ais` skill — section "Driving logged-in chat tabs with the opencode browse CLI".
