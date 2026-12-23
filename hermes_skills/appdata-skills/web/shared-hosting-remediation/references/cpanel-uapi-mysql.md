# cPanel UAPI: MySQL grants (check + add user to DB)

Use when a workflow or app fails with MySQL error 1044 (`Access denied for user to database`) or a CI deploy reads "missing grant on the TARGET host". The fix is a cPanel MySQL grant, not a code change — verify it via UAPI before and after.

## Login (get a session cookie + security token)

The cPanel login endpoint returns a `security_token` (`/cpsess...`) that prefixes every UAPI path:

```python
import json, urllib.request, urllib.parse

base = "https://<cpanel-host>:2083"   # probe base + "/login/" -> 401 means it accepts logins
opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor())  # keeps the session cookie

data = urllib.parse.urlencode({"user": "<cpanel-user>", "pass": "<password>"}).encode()
resp = json.loads(opener.open(f"{base}/login/?login_only=1", data, timeout=20).read())
tok = resp["security_token"]          # e.g. "/cpsess..." - read fresh each session, don't cache
```

- The password must be URL-encoded in the POST body (urlencode does this).
- `cpsess` tokens rotate per login — never reuse across sessions.

## List databases and users

```python
def uapi(path):
    return json.loads(opener.open(f"{base}{tok}/execute/{path}", timeout=20).read())

dbs = uapi("Mysql/list_databases")    # data: [{"database": "..."}, ...] (no privilege fields)
users = uapi("Mysql/list_users")      # data: [{"user": "..."}, ...]
```

## Check existing privileges (BEFORE claiming a grant is missing)

```python
p = uapi(f"Mysql/get_privileges_on_database?user={user}&database={db}")
# NOTE: data is a LIST OF STRINGS, e.g. ["ALL PRIVILEGES"] - not objects.
# If data == ["ALL PRIVILEGES"] the grant already exists; missing grant -> data is None.
```

Check this before re-running CI or editing workflows — the common failure is *assuming* the grant is absent.

## Add a user to a database (grant)

```python
q = urllib.parse.urlencode({"user": user, "database": db, "privileges": "ALL PRIVILEGES"})
uapi(f"Mysql/add_user_to_database?{q}")
```

- Privileges may be `ALL PRIVILEGES` (urlencode handles the spaces) or a comma-separated list.
- cPanel prefix rules: usernames/databases are usually prefixed with the cPanel account name (e.g. `ejaguiar1_<db>`), but on some hosts the DB user is a simple name like `admin`. List first, then grant based on what exists.

## Pitfalls

- **`get_privileges_on_database` data is a string list** — indexing `['privileges']` raises AttributeError. Print the raw JSON.
- **Do not trust the workflow's error text alone**: a run may say "permission blocker" while the grant was fixed after that run. Re-check via UAPI, then re-trigger and confirm the new run is green.
- **Grant check is per (user, database) pair** — sweep all databases the workflow touches, not just the first.
- **Login token expiry**: long audits should re-login if a subsequent UAPI call returns 401.
- **Never put credentials in plain text where avoidable** — read from the host secrets file into a variable (same rule as SKILL.md).
