# Adding / replacing provider keys in FreeLLMAPI

FreeLLMAPI stores configured keys in SQLite, encrypted with AES-GCM. Editing the DB directly
is legitimate and is the only way to bulk-add keys the UI would make you click through one
at a time.

## Where things live

```
%APPDATA%\FreeLLMAPI\freeapi.db          # main DB
%APPDATA%\FreeLLMAPI\.encryption-key     # hex AES key
%APPDATA%\FreeLLMAPI\freeapi.db-wal      # WAL - contains recent writes
%APPDATA%\FreeLLMAPI\freeapi.db-shm
```

**Read the WAL.** A copy of `freeapi.db` alone shows stale state; recent changes live in the
`-wal` file. Copy all three before opening read-only copies:

```python
import shutil, os
for f in ("freeapi.db", "freeapi.db-wal", "freeapi.db-shm"):
    s = os.path.join(APPDIR, f)
    if os.path.exists(s): shutil.copy2(s, os.path.join(tmp, f))
```

## Encrypt / decrypt

This recipe needs the `cryptography` package. If `import cryptography` fails, install it
first (`pip3 install cryptography`) — FreeLLMAPI's own runtime has it, but the default Python
venv may not.

```python
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
hkey = bytes.fromhex(open(os.path.join(APPDIR, ".encryption-key")).read().strip())

def enc(plaintext):
    iv = os.urandom(16)
    out = AESGCM(hkey).encrypt(iv, plaintext.encode(), None)   # ct || tag
    return out[:-16].hex(), iv.hex(), out[-16:].hex()          # -> encrypted_key, iv, auth_tag

def dec(ek, iv, tag):
    return AESGCM(hkey).decrypt(bytes.fromhex(iv),
                                bytes.fromhex(ek) + bytes.fromhex(tag), None).decode()
```

Decrypting every row and comparing the plaintexts across platforms is how you catch one
provider's key written under another provider's name.

## The platform-id constraint (read this before writing)

The catalogue is a **fixed set of platform ids** in `settings` key `catalog_applied_json`:

```python
import json
cat = json.loads(cur.execute(
    "SELECT value FROM settings WHERE key='catalog_applied_json'").fetchone()[0])
valid = {p["id"] for p in cat["platforms"]}      # 102 entries
```

`platforms` holds only `id` and `name`. **A key for a platform id that is not in this set cannot
be served under that platform name** — the provider does not exist in the app's routing table.
But providers absent from the catalogue are still wireable as **`platform='custom'`** rows that
carry their own `base_url` (the same mechanism used for g4f.space, api.axforge.ai, etc.):

1. Insert the `api_keys` row with `platform='custom'`, `label=<host>`, `base_url=<OpenAI-compatible base>`, `status='healthy'`, `enabled=1`.
2. For every servable model, insert a `models` row: `platform='custom'`, `model_id=<upstream id verbatim>`, `display_name`, `key_id=<api_keys.id>`, `source='user'`, `endpoint_scope=<base_url>`.
3. Required NOT NULL columns in `models`: `intelligence_rank`, `speed_rank` (plausible ints, e.g. 70–95 / 50–85), plus `monthly_token_budget` (default ''), `supports_vision` (0), `supports_tools` (0/1). A partial INSERT throws IntegrityError.
4. The router forwards `model_id` verbatim to `base_url` for a custom provider — store exactly what upstream expects (including any `:free` suffix).
5. After writing, run a real completion through the router (`127.0.0.1:31415/v1/chat/completions`, unified key) for each model; a catalogue listing is not proof of routing.

Confirm membership first when you intend to use a real catalog platform; report unsupported
providers separately rather than writing fake `platform` rows.

Roughly a third of the 102 entries are **not chat providers at all** — search, speech, OCR,
vector, and decision endpoints. Getting a key for them does not add chat capacity.

## Writing a key

```python
row = cur.execute(
    "SELECT id FROM api_keys WHERE platform=? AND enabled=1", (platform,)).fetchone()
ek, iv, tag = enc(key)
if row:
    cur.execute("UPDATE api_keys SET encrypted_key=?,iv=?,auth_tag=?,status='unknown' "
                "WHERE id=?", (ek, iv, tag, row[0]))
else:
    cur.execute("INSERT INTO api_keys "
                "(platform,label,encrypted_key,iv,auth_tag,status,enabled) "
                "VALUES (?,?,?,?,?,'unknown',1)", (platform, label, ek, iv, tag))
```

Set `PRAGMA busy_timeout=15000` — the desktop app holds the DB open and a bare connect will
throw `database is locked`.

After writing, verify by **decrypting the row back** and confirming it round-trips to the
value you intended. A committed INSERT is not proof the ciphertext is right.

## Rotating / replacing a key on an already-wired provider

When the user hands you a NEW key for a provider that already has an `api_keys` row (the router
may already show models bound to it), do NOT assume the row carries the new key — decrypt the
stored row first and compare plaintext to the provided key. A row can predate the replacement and
still be `status='healthy'`, served the old credential. Update only on mismatch:

1. `SELECT encrypted_key,iv,auth_tag FROM api_keys WHERE id=<id>` and `dec(...)` — compare to the
   new key (same length, exact match).
2. If different, encrypt the new key (`enc(new_key)`) and `UPDATE api_keys SET encrypted_key=?,iv=?,auth_tag=?,status='healthy',last_checked_at=?,verification_basis=?` on that row.
3. Re-verify by decrypting the row again AND running a completion through the router (`127.0.0.1:31415/v1/chat/completions`, unified key) for each bound model — the model rows already bound to the key id carry over, no re-insert needed.

## Reading the DB back to audit

```python
for platform, ek, iv, tag in cur.execute(
        "SELECT platform,encrypted_key,iv,auth_tag FROM api_keys WHERE enabled=1"):
    print(platform, dec(ek, iv, tag)[:12] + "...")
```

Audit for two failure shapes:

- **The same plaintext under two platform names** — one provider's key misattributed to another.
- **A literal `no-key` shared by many platforms** — legitimate: those are keyless providers.
  It appearing across a dozen ids is expected, not a bug.
