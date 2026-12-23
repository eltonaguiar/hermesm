---
name: app-efficiency-audit
description: Use when auditing a local app for real efficiency wins.
---

# App efficiency audit (Electron, binaries, agent prompt overhead)

Goal: replace "the app feels slow" with counts from the app's own telemetry and byte sizes from its payload.

## 1. Decide what the target actually is before decompiling

Run these checks first — they routinely invalidate the whole "decompile the binary" premise:

- `Get-NetTCPConnection -LocalPort <port>` -> `Get-Process -Id <pid>` -> `.Path` gives the real executable.
- If the path ends in an Electron install (`resources/app.asar` exists next to the .exe), the binary is a stock
  Electron shell and **all application logic lives in `app.asar` (JS), not in native code**. Decompiling is
  wasted effort; extract the asar.
- Look inside `resources/app.asar.unpacked/node_modules` — that is where native payloads (sharp/libvips,
  better-sqlite3, elevate.exe) live. They are dependencies, not logic.
- If the product is Python/Node with a source tree on disk, read the source; there is nothing to decompile.

## 2. Extract app.asar without npm

Header is a Chromium pickle, not plain JSON:

```python
import json, struct, os
def extract_asar(path, outdir):
    f = open(path, "rb"); a, b, padded_json, json_len = struct.unpack("<4I", f.read(16))
    f.seek(16); hdr, _ = json.JSONDecoder().raw_decode(f.read(padded_json).decode("utf-8", "replace"))
    base = 16 + padded_json
    def walk(node, pref):
        for name, info in node.get("files", {}).items():
            p = os.path.join(pref, name)
            if "files" in info:
                os.makedirs(p, exist_ok=True); walk(info, p)
            else:
                os.makedirs(os.path.dirname(p), exist_ok=True)
                f.seek(base + int(info.get("offset", 0)))
                open(p, "wb").write(f.read(int(info.get("size", 0))))
    os.makedirs(outdir, exist_ok=True); walk(hdr, outdir)
```

`padded_json` (3rd uint32) is the offset base — using `json_len` (4th) instead produces
`JSONDecodeError: Extra data`. Use `raw_decode`, not `loads`, to survive padding bytes.

The bundled server is usually one huge file (`build/server.mjs`, several MB). Grep it for constants rather
than reading it: `setInterval(`, `DEFAULT_.*ATTEMPTS`, `*.timeout*`, `Promise.all`, and the app's own error
codes.

## 3. Use the app's own telemetry database, not impressions

Electron apps that route or queue keep SQLite under `%APPDATA%\<App>\*.db`. Open read-only:
`sqlite3.connect(f"file:{path}?mode=ro", uri=True)`.

```sql
pragma table_info(<attempts_table>);   -- never guess column names (error_class vs outcome)
select outcome, count(*) from attempts group by 1 order by 2 desc;
select avg(duration_ms) from attempts where outcome in ('ok','committed');       -- cost of success
select avg(duration_ms) from attempts where outcome not in ('ok','committed');   -- cost of failure
select count(*) from (select req_id from attempts group by req_id having count(*)>1);
select count(distinct model_id) from attempts where model_id not in
  (select distinct model_id from attempts where outcome in ('ok','committed'));   -- dead routes
```

The three numbers that justify a fix: **hours of wall-clock burnt on failed attempts** (sum of duration), **extra
attempts beyond one per request**, and **share of the catalog that never once succeeded**. A retry that costs as
much as a success (e.g. 8.9 s vs 10.0 s) is not free; say so with the mean.

## 4. Agent prompt overhead is measurable — so measure it

The fixed per-turn cost is the sum of: skills index, project context files, memory/profile, tool schemas.

- Skills index = for every `SKILL.md`, `len(name) + len(description) + 5` from YAML frontmatter. A few hundred
  skills is 7k+ tokens **every turn**.
- Check for **duplicate roots** (e.g. a bundled `skills/` plus a user `skills/`): exact-name duplicates both get
  indexed (tokens) and can diverge (a real bug, not just waste).
- Weigh `AGENTS.md`/`CLAUDE.md` by size: lookup tables in the always-on file are the cheapest thing to move into
  a skill reference.
- Report savings in tokens and as a share of the observed per-turn total.

## 5. When the tool in hand can't apply, say so with evidence

If a decompiler is requested for an Electron/Python app, still run it once on the native binary and show the
result (`zword find-string app.exe app.asar` -> only the Electron loader hits). That converts "decompile didn't
help" from an opinion into a measurement, and it is cheap.

## Pitfalls

- `Get-ChildItem`/PowerShell from git-bash: call `powershell -NoProfile -Command` with
  `creationflags=0x08000000`, and quote `$p.Path` in single quotes inside a Python string.
- `glob.glob(recursive=True)` over an Electron install takes 2+ minutes because of the .exe size — target
  `resources/` explicitly.
- Never `outcome<>'success'`: apps rarely use that literal. Enumerate the actual outcome labels first.
- A telemetry table capped at 100k rows is a retention window, not the lifetime total — say "in the retained
  window" in the report.
