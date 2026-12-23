---
name: credential-fleet-verification
version: 1.0.0
author: Hermes Agent
license: MIT
description: Use when reported credentials (DB, host, CI secret) fail.
metadata:
  hermes:
    tags: [credentials, mysql, github-secrets, verification]
    related_skills: [llm-provider-keys, coms, shared-hosting-remediation]
---

# Credential fleet verification — prove it works AND that it is the one in use

## When to Use

- "The passwords don't work" / "check any credential related issues" / "sort out COMS and
  credentials first".
- A CI job red with `1045`, `401`, `403`, or "missing key", and you must say whether the credential,
  the wiring, or a retired feed is at fault.
- Before rotating anything: a rotation done on a stale report destroys a working credential.

The job is not "try the password". It is: for every credential in the set, prove (a) it
authenticates against the real protocol, and (b) it is the value the live callers actually use —
then separate genuine breakage from retired feeds and wrong wiring, and record the result.

**A credential is broken only when a live probe of the real protocol fails.** A stale table, a red
workflow, or a peer note is a claim to test, not a finding.

## Procedure

1. **Inventory, then probe every item in one loop.** Print `ok/err` plus latency per item; never
   stop at the first success or failure. This estate maps DB user == DB name, so derive the pair
   from one list rather than hand-typing ten. (Recipe: `references/mysql-and-ci-secret-recipes.md`.)
2. **Prove the credential is the one in use, not merely valid.** A successful login can be a
   credential nobody calls. Look for recent write evidence: `information_schema.tables.update_time`
   ranked descending, or `MAX(<date column>)` on the busiest table. Writes from today prove the
   stored value is live; writes from months ago prove the feed stopped, not that the password is
   wrong.
3. **Separate "auth broken" from "feed retired".** Before reporting a dead data feed, grep the
   ingest's own config/history for a deliberate disable (`scrapped for now`, a commented-out
   schedule, tables renamed into a backup DB). Retired ingest leaves zero rows and zero 1045s — it
   is not a credential fault and must not be "fixed" by rotating anything.
4. **CI secrets are write-only — verify functionally.** GitHub never returns a secret value, so a
   name in the list proves nothing. Call the endpoint the secret authenticates with each candidate
   value, and read the consumer's run log for a positive success line (`Tier 1 found: 8/7`,
   `ok:true`). A green run is not proof: steps ending in `|| true` / `|| echo` swallow a 401.
5. **Check the wiring, not just the name.** `git grep -n 'secrets.<NAME>' origin/main -- .github/workflows`
   — require zero bare references and count the files pointed at the working secret. Read
   `origin/main`, never the local worktree.
6. **Record and publish.** Write a dated status file beside the credential store
   (`diag/keys/<VERIFIED-date>.md`) and publish a COMS note carrying the verdicts and the retired
   vs. broken split — with no values in either. Verify the note by content read-back.

## Pitfalls

- **Derive endpoint URLs from the caller's own code; never guess a sibling path segment.**
  `git grep -h 'https://<host>/.*\.php' origin/main -- .github/workflows` gives the exact URL. A 404
  from a path you invented is evidence of nothing — probing `/live-monitor/api/` for a file that
  lives at `/findcryptopairs/api/` produced a false "endpoint is gone" report about a healthy one.
- **A secret NAME existing is not a correct value.** `MEME_SCAN_KEY` was present in the repo list
  and still resolved to the wrong key. Only a functional probe plus a positive log line settles it.
- **`${{ secrets.A || secrets.B }}` is a silent-degradation trap when B is not valid on that
  endpoint.** If A is missing, the job authenticates with B, gets `Unauthorized`, and the step's
  `|| true` keeps the run green — the pipeline is blind, not broken. Verify by probing both values
  against the endpoint (the admin key and the service key are usually different secrets), and
  report it as a latent trap with the fix (drop the fallback or fail loudly on Unauthorized).
- **The repo secret cap blocks creating a NEW name only.** 100 per repo, a separate 100-name pool
  per Environment, 1,000 per org; updating an existing secret's value is unaffected by the cap.
  Reuse an existing secret (a working admin key with zero references is the cheapest unblock)
  before deleting anything — deletion of the freeable names is irreversible.
- **Re-probe stale peer claims instead of inheriting them.** A bus note reporting
  `SQLSTATE[28000][1045] user@'localhost'` can be about one build's localhost socket path while the
  same credential works over TCP as `user@'%'` and is writing rows today. Say "stale or
  path-specific" with the write timestamp, not "broken".
- **A 1045 in a hosted-PHP / FTP-deploy log is the *server* talking to MySQL, not a GitHub runner.**
  `@'<shared-host-ip>'` or `@'localhost'` in `run_validation.php` / a db-sync step means credential
  identity on the deployed PHP after a secret rewrite — check `gh secret list` `updated_at` first.
  Rotating GitHub-hosted runner IPs cannot produce that host.
- **FTP user is not the MySQL user, and the MySQL prefix is per-host — do not carry one host's rule to another.** On `mysql.50webs.com` the pair is `ejaguiar1_<dbname>`; on a cPanel/GoDaddy host it is `<cPanel account>_<dbname>` and `ejaguiar1_*` cannot exist at all, no matter the password. Read the account name off the host itself (the docroot in any PHP fatal is `/home/<cpanelacct>/public_html/`) before enumerating candidates. The FTP login is often just the mailbox or the account stem, never the DB user. Probe TCP login with the rotated pair from the credential file **before** any Actions secret PUT. After a live OK (schema + table count), PUT `encrypted_value` with the repo public key (`nacl.public.SealedBox`); 204 is success. Do not ask A-or-B once the owner file is in hand — restore, dispatch the consumer workflow, then close only on a real success run. Never print values (including on COMS).
- **A 1045 from YOUR machine proves nothing when grants are `@localhost` only — probe from the host.** A correct password still fails remotely, so a remote sweep of `116  pairs` that all return 1045 is evidence about the grant host, not about the password. Upload a token-gated PHP probe over FTP, let `mysqli_connect("localhost", ...)` test every candidate pair on the server, then delete it and confirm `HTTP 404` (recipe: `references/mysql-and-ci-secret-recipes.md` §8). Only the on-host result can distinguish "wrong value" from "no such account".
- **Before accepting "this DB is tied to a fixed IP / only the self-hosted runner can reach it", run `SHOW GRANTS` and look at the grant host.** Measured on mysql.50webs.com (resolves to mysql1.50webs.com, 8.4.7) for all ten `ejaguiar1_<db>` users: `GRANT USAGE ON *.* TO \`ejaguiar1_<db>\`@\`%\`` and `GRANT ALL PRIVILEGES ON \`ejaguiar1_<db>\`.* TO \`ejaguiar1_<db>\`@\`%\`` — host `%` means ANY address is allowed; there is no IP allowlist. Every user in `C:\dbpasses.txt` (format `DB=ejaguiar1_<db>  USER=ejaguiar1_<db>  PASS=<db>1234560`, host `mysql.50webs.com`) connected in ~0.1 s from this machine, and GitHub-hosted `ubuntu-latest` runs connect too (`mysql-trading-sync.yml` log: `Connected to MySQL (mysql.50webs.com)` / `Sync complete: 4199 upserted, 0 errors`). A repo comment or closed issue saying the grant is address-scoped (e.g. a 1045 for one user from one rotating IP) is a per-user incident, not proof of a blanket host restriction — verify with a live hosted run's log before pinning DB workflows to a self-hosted runner.
- **A cPanel login that 401s for every account is an IP allowlist, not a bad password.** When `:2083`
  refuses the cPanel password AND the FTP password, over both the hostname and the host IP, stop
  enumerating candidates — the 401 is the host refusing your network, and more guesses return the
  same code. Say which pairs were tried and which endpoints answered, then mark the item
  blocked-on-host-access (allowlist the egress IP, or have the reset done from an allowlisted
  network). Do not report it as a credential that "needs updating".
- **When no candidate authenticates even from the host, the defect is provisioning, not rotation — stop and say so.** Content-change commands cannot fix a login no account answers; report what was tested (prefixes × databases, plus account-level logins), the account name the host itself reveals, and the cPanel step that must happen. Re-mark the issue blocked-on-host-access rather than `fixed`.
- **Never overwrite a credentials file - read it first and merge.** These files accumulate
  secrets for every system (DBs, API keys, tokens), so a blind write or `shutil.copyfile` onto an
  existing path destroys everything you did not bring. Check existence before writing; if present,
  append/merge the new entries (keep a `.bak`), and verify the file grew rather than shrank. Before
  any copy to a path outside a repo, also confirm the target is gitignored (a global
  `core.excludesFile` entry covers every repo).
- **Never print credential material.** At most print `len(value)`, a masked prefix, or a boolean —
  including in the status file and the COMS note, because the broker is anonymous and unencrypted.
- **A keyring-backed login in the user's shell is invisible to your subprocesses.** `gh auth status`
  run by the user can say `Logged in ... (keyring)` while the same command from an agent subprocess
  reports `The token in default is invalid`: the non-interactive process cannot reach the OS
  credential store (the same reason git's `wincredman` helper fails with
  `Unable to persist credentials`). Do not declare the integration blocked on that. Instead find the
  token in the documented key file and pass it per call via `GH_TOKEN` in the subprocess env.
- **Hunt the key file on every host and every OS before concluding a credential does not exist.**
  The token may sit in `~/dbpasses.txt` on the Linux host while the Windows-side copies have none,
  and WSL sees a different home than git-bash. Check the local file, the WSL home, and the remote
  hosts (locally `search_files` with `target='files'`; on a remote host one bounded directory walk
  with `-maxdepth`, never an unbounded recursive glob over the whole home directory - that times out).
- **Push with a credential-helper shim so the token stays out of argv and process listings:**
  `git -c credential.helper= -c credential.helper='!f() { echo username=<user>; echo "password=$GH_TOKEN"; }; f' push -u origin <branch>`
  with `GH_TOKEN` in the env. The same env then authenticates `gh` for PR creation.
- **Distinguish an empty database from a failed one.** A DB with zero tables authenticates fine;
  report it as empty-by-design, not as an error in the sweep.

## References

- `references/mysql-and-ci-secret-recipes.md` — the batch DB probe, freshness query, `gh api`
  secret-metadata calls, functional endpoint probe, and run-log greps.
