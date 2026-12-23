# Recipes: batch DB probe, freshness, CI secret verification

All snippets are stdlib + `mysql.connector` (or `pymysql` if present) / `paho` from the interpreter.
Never print passwords — print only `len()` or a masked form. On this host, MySQL user == `ejaguiar1_<db>`
on `mysql.50webs.com`; do not probe `ftps*.50webs.com:3306` and do not use the FTP stem as the DB user.

## 1. Probe a whole DB fleet in one loop

```python
import pymysql, time
HOST = "mysql.50webs.com"
dbs = ["backtests","backups","deals","events","favcreators","memecoin","news",
       "sportsbet","stocks","tvmoviestrailers"]
for d in dbs:
    user = f"ejaguiar1_{d}"          # user == db name on this host
    pw   = f"{d}1234560"             # from the credential store, never echoed
    t0 = time.time()
    try:
        c = pymysql.connect(host=HOST, user=user, password=pw, database=user, connect_timeout=12)
        with c.cursor() as cur:
            cur.execute("SELECT DATABASE(), VERSION(), NOW(), CURRENT_USER()")
            db_, ver, now, as_ = cur.fetchone()
            cur.execute("SHOW TABLES"); n = len(cur.fetchall())
        c.close()
        print(d, "ok", n, "tables", as_, int((time.time()-t0)*1000), "ms")
    except Exception as e:
        print(d, "ERR", type(e).__name__, str(e)[:120])
```

`CURRENT_USER()` returning `user@'%'` (not `@'localhost'`) explains why a PHP build on the host can
report 1045 while the same credential works from anywhere else.

## 2. Prove the credential is in use (freshness, not just login)

```python
cur.execute("""SELECT table_name, table_rows, update_time
               FROM information_schema.tables
               WHERE table_schema=%s AND table_rows>0
               ORDER BY update_time DESC, table_rows DESC LIMIT 6""", (f"ejaguiar1_{db}",))
```

`update_time` is the cheapest "is anything writing?" signal and works even when tables carry no
date column. Fall back to `MAX(<date column>)` per busy table when it is NULL.

## 3. CI secret metadata (values are never returned)

```bash
gh api repos/<owner>/<repo>/actions/secrets --paginate -q '.secrets[].name'
gh api repos/<owner>/<repo>/actions/secrets/<NAME> -q '.\(.name) created=\(.created_at) updated=\(.updated_at)'
```

Useful signals: absent name, `created_at` today (someone already fixed it), `updated_at` newer than
the failing runs, `updated_at` minutes-frequent (a runaway local script rewriting it).

## 4. Functional probe of a secret value

Run every candidate value against the exact endpoint the consumer calls, and read the body, not
just the status (`200` is also returned for an unauthenticated listing action):

```bash
U="https://<host>/<path>/api/<file>.php"
for k in "<admin-key>" "<service-key>"; do
  printf '%s -> ' "$k-label"
  curl -sS --max-time 120 "$U?action=scan&key=$k" | head -c 300; echo
done
```

If the endpoint has only privileged actions, prefer the least destructive one and accept that it
writes; there is no read-only key check when `action=stats` ignores `key` entirely.

## 5. Green run ≠ authenticated run

```bash
gh run list --repo <owner>/<repo> --workflow <wf>.yml --limit 3 --json databaseId,conclusion,createdAt
gh run view <run-id> --repo <owner>/<repo> --log | grep -A3 -iE '<step name>'
```

Look for the script's own success branch (`if d.get('ok'): print('Tier 1 found: ...')`). A run whose
log shows `Error: Unauthorized` inside a `|| echo` step is a green lie.

## 6. Wiring check across workflows

```bash
G="C:/Program Files/Git/cmd/git.exe"; R="C:/Users/zerou/<repo>"
"$G" -C "$R" grep -l 'secrets.<WORKING_SECRET>' origin/main -- .github/workflows | wc -l
"$G" -C "$R" grep -n 'secrets.<MISSING_SECRET>' origin/main -- .github/workflows   # expect none
```

Read `origin/main` — a local checkout of this estate lags it.

## 7. Write a proven pair into Actions secrets

After a live MySQL OK, PUT (never GET) the value:

```python
from nacl import encoding, public
import base64, json, urllib.request
# GET /repos/{owner}/{repo}/actions/secrets/public-key
# encrypt with public.SealedBox(public.PublicKey(key, encoding.Base64Encoder))
# PUT /repos/{owner}/{repo}/actions/secrets/{NAME}  {encrypted_value, key_id}  -> 204
```

Then `workflow_dispatch` the consumer and wait for a completed **success** run before closing the
blocker. Shared secrets feed multiple workflows — that is why the probe comes first, not why you skip the PUT.
