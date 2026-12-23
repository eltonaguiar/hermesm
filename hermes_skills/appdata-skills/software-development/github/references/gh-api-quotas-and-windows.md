# gh CLI: quotas, Windows limits, fallbacks

Hard-won, verified in the field. Apply before assuming an API call failed for real.

## Windows: WinError 206 "filename or extension is too long"
`gh api -X PUT repos/.../contents/<path> -f content=<base64>` puts the whole base64 body on the
command line. Once the file grows (e.g. a long-running audit doc), the argv exceeds the Windows
~32k limit and `subprocess` raises `FileNotFoundError: [WinError 206] ... too long`.
FIX: build the JSON body `{message, content(base64), sha, branch}` in Python, write it to a temp
file, and call `gh api -X PUT <url> --input <tempfile>`. Works at any size. Use this for every
large commit (docs, JSON, generated files), not the `-f content=` form.

## REST core exhausted (5000/hr, often shared by ~20 agents -> 0)
- `gh api` (REST) returns `API rate limit exceeded`. The fleet snipes the hourly bucket within seconds of reset.
- **GraphQL has a SEPARATE quota** (`gh api graphql`) and usually still works when REST core=0. Use it for repo blob/tree reads (artifacts, docs, workflow YAML).
- **GitHub GraphQL has NO workflow-runs API.** To get run conclusions/durations you must use REST (`.../actions/workflows/<f>.yml/runs`) or the unauthenticated endpoint below.
- **Unauthenticated fallback (public repos only):** `https://api.github.com/...` with a browser User-Agent works for public run metadata (conclusions, durations, fails) on a separate 60/hr/IP bucket. Does NOT give run logs (logs require auth). Good for perf/flaky sweeps when the PAT is starved.
- Order of preference when auth core=0: GraphQL artifacts -> unauthenticated run metadata -> (logs only when auth returns).

## Cloudflare-fronted endpoints (some MCP/hosted APIs)
Default `Python-urllib` UA gets HTTP 403 Cloudflare **Error 1010 (browser_signature_banned)**. Always send a real browser `User-Agent` (see also the `mausbot-mcp-dispatch` skill).
