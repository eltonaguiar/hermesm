# Changing repository secrets safely

Secrets are a shared dependency with no version history. A workflow that reads
`secrets.FOO` is coupled to a value nobody can diff, and GitHub keeps no audit of what it was.

## Before changing or blaming a secret

1. **Enumerate every consumer by name.** Grep the workflow tree for the secret identifier, not a
   variable that happens to carry it:

   ```python
   import glob, os, re
   for p in glob.glob('.github/workflows/*.yml'):
       t = open(p, encoding='utf-8', errors='ignore').read()
       if 'TORONTOEVENT_DB_' in t:
           print(os.path.basename(p), sorted(set(re.findall(r'TORONTOEVENT_DB_[A-Z]+', t))))
   ```

   Blast radius is routinely larger than the workflow in front of you — one pair of DB secrets is
   commonly read by the sync jobs, the mirror, the deploy jobs and the API config writer.

2. **Read timestamps before suspecting code.** `gh secret list -R <owner>/<repo>` prints
   `NAME<TAB>UPDATED_AT`. A secret updated minutes ago is a change event; an untouched one is not.
   The timestamp is **last update, not creation** — a secret that looks brand new may be an old
   value that was overwritten, which is the opposite conclusion.

3. **Ask what the workflow looked like when it last worked.** `git show <sha>:<workflow>` for the
   revision behind a known-good run, and compare which secret names it consumed. If the names are
   identical and the run was green then, the code is not the defect — the values are.

## The hard limit

GitHub does not retain previous secret values. Once overwritten, the prior value is gone unless it
still exists in the hosting panel, a backup, or the operator's notes. Do not spend calls trying to
recover it from the API; there is no endpoint that returns a value, only the name and timestamp.

So a secret overwrite is an **operator action**, not an agent fix. Deliver:

- the exact secret names and the timestamp each was changed;
- every consumer (from step 1);
- the observed before/after endpoint or job behaviour;
- the two commands to restore it (`gh secret set NAME` prompts and does not echo), plus the one
  command that proves the fix afterwards.

Never ask for, accept, or type the value in chat.

## Probing credentials you cannot see

Shared-hosting MySQL (cPanel/GoDaddy style) grants by **source host**: `user@'localhost'` for the
server's own PHP, or a whitelisted IP. Connecting from outside therefore returns

```
(1045, "Access denied for user 'x'@'142.181.219.3' (using password: YES)")
```

for *every* password, including correct ones. That error means the grant is host-scoped — it is
**not** evidence the password is wrong, and a port that answers is not evidence credentials are
recoverable. Only two things settle it: a connection from inside the account, or the hosting panel.

A remote database with no host restriction is different — there the 1045 is real and a candidate
password can be tested directly.

**Test the USER shape before you conclude the host is unreachable.** One shared host answered
`1045 Access denied for user 'admin'@'<my-ip>'` for all ten databases with their correct passwords,
and the same ten connected immediately once the user was the **database-scoped account**
(`<prefix>_<dbname>`). `admin` was the cPanel account user, which owns no database grants — a
wrong-username 1045 is byte-identical to a wrong-password 1045. Probe a candidate list of users
(`<prefix>_<db>`, `<prefix>`, the panel user) against one database and only then generalise; a
single failing username is not a failing host.

## Multi-field generated config: pin all of it or none

A generated credentials file (`DB_HOST` / `DB_USER` / `DB_PASS` / `DB_NAME`) usually draws from one
secret set. Repairing only the fields whose symptom you measured while leaving the others fed by
the same broken secrets turns one failure into a different one — an empty result set becomes
`Access denied`, which reads as a regression from your own fix.

Fix the source, or pin all four consistently, and re-run before claiming improvement.

## A missing secret is an empty string, not absent

When a workflow references `${{ secrets.MISSING }}`, GitHub sets the environment variable to `''`.
So `os.environ.get('MISSING', 'fallback')` returns `''` — the default never applies. Write
`os.environ.get('MISSING') or 'fallback'`, and keep a guard that refuses to deploy a config
containing a placeholder or an empty user/password. Failing closed is the correct state; a green
run that shipped an unauthenticated config is not.

## A secret list is PAGINATED — absence from page 1 is not absence

`gh api /repos/{o}/{r}/actions/secrets` returns **30 by default**. Reading that single page and
concluding "the secret does not exist" is wrong and gets repeated back to the operator as fact: a
repo showed exactly 30 secrets alphabetically through `DISCORD_*`, the name under test sorted just
past it, and the list was really 95 long. Always page until empty:

```python
secs, page = [], 1
while page <= 5:
    r = subprocess.run([GH, 'api', f'repos/{R}/actions/secrets?per_page=100&page={page}'],
                       capture_output=True, text=True)
    rows = json.loads(r.stdout).get('secrets', [])
    if not rows:
        break
    secs += rows
    page += 1
```

A round number (30, 100) in the result is the tell that you hit the page limit. The same trap
applies to `gh secret list`, which prints a fixed page unless you raise `--limit`.

## Prove a secret by running something, not by reading the list

Secret **values** are unreadable in every API and UI view, so "I set it" and "it works" are
different claims. Close the loop by dispatching a workflow that uses it and require two things in
the log: the env block showing the value masked (`DB_PASS_STOCKS: ***` — proving it is non-empty
rather than empty-string), and the tool's own success line (a real row count, a `GREEN` verdict,
a commit). A run that is green with the variable absent is the failure mode this catches.

Pick the cheapest workflow that genuinely reads the credential, dispatch it, and read the log — an
`updated_at` timestamp from the API is evidence the write landed, never evidence the value is right.

## Keep the rotation map next to the store, not in your head

When several databases rotate at once, record `db name -> password` plus the host and the user
convention **in the operator's credentials file** under a dated header, and note which repo secret
consumes which database by reading the code's own default:

- `audit_sync.py` naming its remote target, or `db_env.py` declaring `DB_PASS_<DB>` canonical, is
the authority for mapping a generic `DB_PASS` to a specific database. Do not infer it from the
secret's name.
- A secret that is a JSON map (`DB_PASSWORDS_JSON`) is keyed by the **short database name**
  (`{'stocks': ..., 'sportsbet': ...}`); rebuild the whole map when rotating rather than patching
  one key, and say which keys you wrote.
- Leave blobs whose schema you cannot read (an old combined-credentials JSON) untouched and report
them — overwriting blind loses whatever else they hold.
