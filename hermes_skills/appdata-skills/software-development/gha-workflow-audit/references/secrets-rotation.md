# Rotating database credentials across a workflow fleet

Use when the owner hands over new passwords and expects every workflow to keep working. The failure modes are all about
mapping, not about typing.

## 0. Apply on receipt; ask nothing

When the owner supplies credentials or a credential mapping, the next message is the work, not a plan. Do not ask whether
to apply them, and do not offer "test-first vs apply-now" as a menu — a second round trip on data already given reads as
not listening. Run the safe order below silently in one pass, then report: test each credential, map from code, write the
secrets, prove it in CI. State afterwards only what you deliberately did NOT do (an unreadable JSON blob you refused to
overwrite, a host you do not own) — that is new information, not a permission request.

## 1. Establish the login convention empirically, not by assumption

Shared hosts often use **the database name as the username**. Test candidate users against ONE known database before
touching anything:

    for u in "<prefix>" "<prefix>_<db>" "<db>" "admin"; do
        python -c "import pymysql,sys; pymysql.connect(host=H,user='$u',password=P,database=D,connect_timeout=8)" && echo "$u OK"
    done

`admin` failing with `(1045, "Access denied for user 'admin'@'<your-ip>'")` says nothing about the password — it says the
user is wrong. Do not report bad credentials from a wrong username; keep testing users until one authenticates.

A successful connect also gives you free evidence the password is live server-side *and* a health signal: count tables
(`SELECT COUNT(*) FROM information_schema.tables WHERE table_schema=%s`). A database that authenticates with zero tables
is worth flagging (placeholder or never populated), not counting as healthy.

## 2. Map each password to its secret by reading code, not by name

Secret names lie. Resolve the mapping from the consumers:

- grep the tree for each secret name and read the assignment: a sync module that documents `Remote MySQL: <db>` or a
  `db_env.py` that names one secret canonical settles the ambiguous ones.
- When several secrets clearly mean "the main database" (`DB_PASS`, `DB_PASSWORD`, `MYSQL_PASSWORD`, `AUDIT_DB_PASS`),
  the deciding fact is which database the primary writer targets — not which name sounds central.
- A JSON blob secret (`DB_PASSWORDS_JSON`) is usually `{short_db_name: password}`; confirm the key shape from the read
  site (`.get("sportsbet")`, `['backups']`) before rebuilding it.

## 3. Secret inventory is PAGINATED

The Actions secrets API returns a page of 30 by default. "FRED_API_KEY is not among them" was wrong — the repo had 95.
Always page it out (`per_page=100&page=N` until empty) before declaring a secret missing, and if you already told the
owner it was absent, correct yourself explicitly.

## 4. Never blind-overwrite a secret you cannot read

Secret values are unreadable by design. That means you cannot merge into an existing JSON blob without knowing its
schema: overwriting it can drop every key you did not know about. Set the secrets whose mapping you resolved, and leave
the unreadable blobs in place with an explicit note — "cannot merge, schema unknown, still dated from <old>" — rather
than guessing. If the read site documents the full key set, rebuild the blob complete; otherwise stop.

## 5. Prove it in CI, not just locally

Writing secrets is configuration; the deliverable is a run that uses them. Dispatch a workflow that actually connects
(a DB freshness / sync job), then read its log for:

- the secret-present marker (`DB_PASS_STOCKS: ***` — masked means non-empty),
- the script's own success line (e.g. `Overall DB freshness: GREEN`),
- the ABSENCE of `Access denied`.

A local pymysql connect proves the password; the dispatched run proves the secret wiring.

## 6. Quotas that gate this work

`gh secret set` is a core-REST write, so it fails while core is exhausted even though `gh pr merge` / `gh pr list`
(GraphQL) still work. Sequence long jobs so the secret writes happen when core is available, and poll the reset rather
than retrying blindly.
