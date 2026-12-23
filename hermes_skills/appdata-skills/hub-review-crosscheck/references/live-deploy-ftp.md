# Live deploy to findtorontoevents.ca (50webs FTP)

## Why this file exists
`findtorontoevents.ca` is Apache on 50webs FTP, **not** GitHub Pages. Pushing to `origin/main` updates the GitHub repo only; the public site is refreshed exclusively by `tools/deploy_audit_files.py`. Treat "pushed" and "live" as two different claims — verify each separately.

## The deploy tool
File: `tools/deploy_audit_files.py` in the findtorontoevents repo.

- It reads a hardcoded `UPLOADS` list of `(local_path_relative_to_repo, remote_path_on_50webs, optional_tag)` tuples.
- Uploads via FTPS to `ftps2.50webs.com`, user from `FTP_USER`, password from `FTP_PASS` env vars (the tool exits 2 without them).
- After upload it verifies by HTTP GET with `Range: bytes=0-0` (50webs returns 412 on urllib HEAD, so it uses GET+Range) — expects 200/206.
- Missing LOCAL files are SKIPs, not failures (CI runners often lack gitignored data files).

## Adding a new artifact
1. Add a tuple to `UPLOADS` (mirror to both `/findtorontoevents.ca/audit/` and `/findtorontoevents.ca/audit2/` — the site generally serves `/audit2/`, and some pages only exist there).
2. Confirm local path resolves: the tool joins against the repo root; a file outside the repo (e.g. in `hub_backtest_.../`) needs a `../hub_backtest_.../` style relative path.
3. Dry-run first: `python tools/deploy_audit_files.py --dry-run` and grep for the new tuple — it must show `OK [tag] ... (DRY-RUN would upload N bytes)`, not `SKIP (local missing)`.
4. Run for real with `FTP_USER`/`FTP_PASS` set: `python tools/deploy_audit_files.py --only <tag>`. If creds are unavailable, the artifact is repo-only until someone with creds runs it.
5. Verify live: `curl -s -o /dev/null -w "%{http_code}" https://findtorontoevents.ca/audit2/<file>` → expect 200.

## Pitfalls
- **A `git push` never touches the live site.** Always probe the public URL before claiming a page is deployed (subagents have burned time verifying "deployments" that only existed in the GitHub repo).
- **Top-level `/audit2.html` is a dead link; real pages live under `/audit/audit2.html`.** The live site's 404 at top-level paths is expected, not a regression.
- **`strategies.html` is generated, not a static file.** To integrate content into it, edit the generator `tools/strategy_hub.py` (or add a submission) and re-run it — hand-editing the output file gets clobbered on the next regen.
- **Nearest-local-server docroot discovery**: use `curl` + md5 compare against candidate files, never a recursive `find` across the user tree (memory hazard, see SKILL.md pitfalls).
