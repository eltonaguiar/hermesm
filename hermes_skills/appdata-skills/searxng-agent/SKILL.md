---
name: searxng-agent
description: "Use SearXNG metasearch from Hermes agents."
version: 1.0.0
author: Hermes Agent
license: MIT
platforms: [windows, linux]
metadata:
  hermes:
    tags: [research]
    category: research
---
# SearXNG Agent

Metasearch via the SearXNG instance on the GX10 host.

## Where it runs

SearXNG listens on `127.0.0.1:8888` **inside** a docker container on the GX10
(ssh alias `eltonsgx10`), not on the host, so a plain curl from the host gets
nothing. Reach it with `docker exec <container> curl ...` over SSH.

It is managed by the container's **supervisord** (`[program:searxng]` →
`/home/cua/workspace/searxng/run.sh`, user `cua`, autostart+autorestart), so it
survives container restarts. Control it with
`docker exec <container> supervisorctl status|restart searxng` instead of
starting it by hand.

## Probe for the container (ids change when VMs are recreated)

```bash
ssh eltonsgx10 'for c in $(docker ps --format "{{.Names}}" | grep openmausbot); do code=$(docker exec $c curl -s -m 8 -o /dev/null -w "%{http_code}" "http://127.0.0.1:8888/search?q=test&format=json" 2>/dev/null); echo "$c -> $code"; done'
```

The one printing `-> 200` is it (at time of writing
`openmausbot-computer-4b5f63aa5fe3d2cc`).

## Query

```bash
ssh eltonsgx10 "docker exec <container> curl -s -m 30 'http://127.0.0.1:8888/search?q=CME+futures&format=json'"
```

`format=json` is required; without it you get HTML. `unresponsive_engines:
[["duckduckgo","CAPTCHA"]]` is normal - other engines still return results.

## Helper script

`python C:/Users/zerou/diag/searxng_q.py "query" [--json] [--limit N]` - probes
for the container, queries, and prints title/url/snippet (or raw JSON). Use it
instead of hand-building the SSH command.

## Repair when every container answers 000 (VM rebuild wipes it)

SearXNG runs from source at `/home/cua/workspace/searxng/` inside the container and does
**not** survive a VM reboot/rebuild. The install dir carries `SEARXNG_FOR_AGENTS.md`,
`settings.yml`, `start.sh` and `searxng-master/`.

```bash
C=openmausbot-computer-<id>
# 1. start it
docker exec $C sh /home/cua/workspace/searxng/start.sh
# 2. if this.log shows ModuleNotFoundError (e.g. msgspec) after a rebuild, install deps
#    into the existing venv, then point start.sh at that venv python:
docker exec $C sh -c 'cd /home/cua/workspace/searxng/searxng-master && /opt/venv/bin/pip install -q -r requirements.txt'
docker exec $C sh -c "sed -i 's|python3 -m searx.webapp|/opt/venv/bin/python -m searx.webapp|' /home/cua/workspace/searxng/start.sh"
# 3. restart and verify HTTP 200
docker exec $C sh /home/cua/workspace/searxng/start.sh
docker exec $C curl -s -m 15 -o /dev/null -w '%{http_code}' 'http://127.0.0.1:8888/search?q=test&format=json'
```

Check `searx.log` in that dir for the real error - the server exits silently otherwise.
System `python3` in the container has no searxng deps; the working interpreter is
`/opt/venv/bin/python`. It still won't auto-start after a reboot unless a boot hook is added.

## Pitfalls

- **`sqlite3.OperationalError: attempt to write a readonly database` / engines crashing**: the cache DBs live in `/tmp/sxng_cache_*.db` and go unwritable when searx was started as **root** (docker exec default) - even a fresh root connection then gets SQLITE_READONLY and google cse dies at `CACHE.get`. Fix: kill the searx process, `rm -f /tmp/sxng_cache_*.db*`, restart with `docker exec -u cua <C> sh /home/cua/workspace/searxng/start.sh` so new cache files are cua-owned. The cache is disposable - never try to repair those files.
- `duckduckgo -> CAPTCHA` on every query is an external rate-limit on this IP; it is not a local defect and other engines still answer. Do not "fix" it by hammering.
- Do NOT ssh to `192.168.2.52` directly - port 22 times out; use the `eltonsgx10` alias.
- Do not assume a `searxng` container exists - it runs inside an openmausbot VM container.
- "Down" is not an acceptable final status: probe containers, then repair (section above).
- Keep queries URL-encoded (`+` for spaces).