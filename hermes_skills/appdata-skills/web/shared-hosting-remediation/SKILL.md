---
name: shared-hosting-remediation
description: "Use when clearing cPanel/FTP blocks and .htaccess malware."
version: 1.0.0
author: Hermes Agent
license: MIT
platforms: [windows, macos, linux]
metadata:
  hermes:
    tags: [cpanel, ftp, htaccess, hosting, firewall, malware, godaddy]
    category: web
    related_skills: [blocked-page-recovery, agent-fleet-comms]
---

# Shared-hosting remediation (cPanel / FTP / .htaccess)

## When to use

Administering a shared-hosting account to change what the web server allows or serves: clearing or adding
IP blocks, editing `.htaccess` directives, removing injected doorway files, and proving the site still comes
up afterwards. Typical triggers: "clear these IP ranges", "the IP blocker page", "clean up the infected
.htaccess", "why is this domain 403". For MySQL grant check/add via cPanel UAPI (e.g. a deploy failing
with error 1044), see `references/cpanel-uapi-mysql.md`.

## Hard rules — these apply to every instance

1. **Classify before you delete. A malware-injected blocklist is not evidence that every entry is wrong.**
   Attacker tooling adds `deny` rules to hide from scanners, and some of those rules happen to target genuinely
   malicious hosts. Deleting the file wholesale unblocks real threats and is not reversible from memory. Resolve
   each entry (forward-confirmed rDNS, ASN, Spamhaus/SBL, the vendor's published `googlebot.json`) and split the
   list into *keep* / *wrong target* / *unknown* before touching it. If you cannot classify, delete nothing and
   report the list.
2. **Snapshot to the server under a new name before you overwrite anything.**
   `STOR .htaccess.bak-<purpose>-<stamp>` with the exact original bytes, then write the new file. Keep the local
   copy too.
3. **Verify by parsed shape and HTTP status, and roll back automatically on failure.** A 500 after an
   `.htaccess` write takes the whole site down. Probe one or more URLs immediately after the upload and restore
   the backup on any unexpected status.
4. **Never print a credential.** Read it from the host's own secrets file into a variable, pass it straight to the client, and mask it in any output (`pass:<N chars>`). Do not paste it into chat or a commit. **A CI FTP 530 is not permission to skip the file.** Parse the labelled FTP block (host/user/pass lengths only in output), then `FTP`/`FTP_TLS` login to the same hostname the workflow uses. If that password 530s from both this box *and* the self-hosted runner that just deployed green, the file is stale — do **not** `secret set` it over a working `FTP_PASSWORD_*`. Ask the fleet for the live *username* only; never put a password on COMS.
5. **Establish which layer owns the control before choosing a tool.** Different layers need different edits;
   guessing produces a change that appears to work in one UI and does nothing on the wire.

## Procedure

### 1. Get the credential without echoing it

Copy the relevant block out of the host's secrets file into a scratch file, then parse it in-process:

```python
raw = open("ftp_creds.txt").read()
user = re.search(r"^\s*user:\s*(\S+)", raw, re.M).group(1)
passwd = re.search(r"^\s*pass:\s*(\S+)", raw, re.M).group(1)
print("user:", user[:3] + "***", "| pass len", len(passwd))   # mask on display
```

### 2. Connect

The FTP host is normally the cPanel server hostname from the panel URL, port 21, Pure-FTPd on GoDaddy-class
hosts. Log in with an account user that lands in the account home (`pwd` = `/`), and set `TYPE I` before every
transfer so bytes round-trip unchanged.

```python
f = ftplib.FTP(); f.connect(host, 21, timeout=30); f.login(user, passwd)
f.voidcmd("TYPE I")
```

### 3. Find where the control actually lives

**cPanel's IP Blocker is a view over `deny from` lines in the docroot `.htaccess`.** Confirm the mapping before
relying on it: read the rows the panel displays and check they appear in the file. When they match, editing the
file is exactly equivalent and vastly faster than clicking a Delete link per row — and it also catches the far
larger set the paginated UI never shows.

Read the file and profile it before changing it:

```python
deny = re.findall(r"deny from\s+([0-9.]+(?:/\d+)?)", txt, re.I)
print("lines", len(txt.splitlines()), "deny", len(deny), "unique", len(set(deny)))
print(collections.Counter(i.split(".")[0] for i in deny).most_common(15))   # composition by /8
```

A `.htaccess` of tens of kilobytes that is thousands of `deny` lines is itself a defect: Apache parses it on
every request for the whole document root.

### 4. Transform, assert, upload, verify

```python
assert b"deny from" not in out.lower()      # what you intended to remove is gone
assert b"RewriteEngine" in out              # you did not truncate the file
```

Upload binary, then re-download and re-assert, then probe over HTTPS. Return code 200 with a plausible body
length on the main page is the pass condition; anything else restores the backup.

`scripts/ftp_htaccess.py` implements steps 2-4 end to end (`dump`, `strip-deny --keep`, `block --ips`), always
backs up, and auto-restores on a bad probe.

## Same-length password is not the live password — prove the pair before overwriting a secret

A password in a local notes file and the password in a CI secret can be the same length and still differ.
Measured: a Nov-25 `50WEBS_FTP` line (21 chars, no whitespace) 530'd from two hosts on three hostnames,
while `FTP_PASSWORD_50WEBS` (also 21 chars) logged in for all four secret sets in the same hour. Writing the
file value over the working secret would have turned a green deploy red.

- Test the file pair with the SAME client and protocol the deploy uses (`lftp` with `set ftp:ssl-force true`,
  `set ssl:verify-certificate no`, then `cls -1 /`) from the runner host. `open -u` succeeding proves nothing —
  `lftp -f` can exit 0 after a failed login; a listing line is the proof.
- 530 on every username variant (`user`, `user@domain`, `domain`) is a value mismatch, not a username problem.
  Failed logins also feed a per-IP throttle: stop after a handful and prove state with a read-only CI probe.
- Cheapest authoritative check: dispatch the repo's own credential probe and read its shape lines
  (`user_len`, `pass_len`, `host_len`, `has_at`) plus `OK/FAIL` per pair. No secret is printed, and a pass_len
  equal to your file's narrows "530" to "same shape, different value".
- Sync direction is always secret → file, and only after a real listing succeeds. Never file → secret on an
  unverified password.

## Writing block rules

- **Apache 2.4:** `<RequireAll>` / `Require all granted` / `Require not ip <addr>` — explicit, needs no legacy
  module.
- **Bare `deny from <addr>`** (what cPanel and this malware family emit) only takes effect with
  `mod_access_compat` and an `Order` context; it works on these hosts but is the legacy path. Prefer the
  `Require` form for anything you author.

## Pitfalls

- **ftplib dies with `error_reply: 200 TYPE is now 8-bit binary` when a `retrbinary`
  follows a directory walk.** The server answers the passive-mode `PASV` command with the
  reply to the previous `TYPE I` instead, so `parse227` raises and the transfer aborts
  even though the connection is healthy. It kills a long audit at exactly the file you
  most want (`/.htaccess` at the account root, after thousands of listings). Guard it:
  wrap every `retrbinary` in `try/except ftplib.error_reply` and on that specific error
  re-issue `voidcmd("TYPE I")`, sleep ~1 s, then retry once; or simply fetch the
  high-value files on a *fresh connection* after the walk finishes. Never let a scan
  report success when the last `RETR` raised - a truncated walk reads as "clean".
- **Repeated ASCII uploads double the carriage returns.** A file edited and re-uploaded in ASCII mode
  accumulates `\r\r\n`; splitting on `\r\n` then rejoining reproduces the doubling, and the file reads as
  `\r\r\n` in your output. Detect it (`b"\r\r\n" in data`) and normalize to `\n` explicitly in the same
  write — do not assume your round-trip is clean because the site still serves.
- **Separate the malware artefact from the security control.** A cloaking rule (`RewriteRule … de/index.php`)
  and the deny list are two different payloads serving one purpose: the rule routes scanner traffic to a
  doorway, the deny list keeps scanners from reaching the site at all. Removing one does not fix the other,
  and reporting only the list you were asked about leaves the active half in place. Name both.
- **A log file with a fresh mtime means the compromise is live, not historical.** An injected directory whose
  `visit.txt` was written minutes ago is still receiving traffic; say so plainly rather than describing the
  infection in the past tense.
- **A domain that 403s with no `.htaccess` in its folder is not a blocklist problem.** Check for the file
  before blaming deny rules; the cause is usually the document root, a missing index, or permissions.
- **Do not remove backup artifacts or the payload on the way past.** The `.bak` you uploaded is the restore
  path, and the payload directory is evidence; leave both and report their paths.
- **A 412 is the WAF refusing your client, not proof the file is blocked.** `.bak`, `.old` and `.swp` on these
  hosts answer `curl` with `412 Precondition Failed`. You cannot distinguish "denied" from "challenged" at that
  status, so report such paths as **unproven** and never count them into a "nothing is exposed" conclusion. A
  real `403` (and, in a directory with no catch-all rewrite, a `404`) is the only trustworthy denial signal.
- **A directory answering 500 to everything is broken, not leaking.** Probe a path inside it that cannot exist
  (`<dir>/guardprobe-does-not-exist.txt`). If that also returns 500, a directive in that directory's
  `.htaccess` is fataling for every request and no file there is being executed or disclosed — this is a site
  bug to report, not an exposure. If the nonexistent path 404s while a specific `.php` 500s, that file is
  dying during load (see the 500-vs-403 comparison above).
- **In a directory with catch-all rewrites a 404 does not mean blocked.** An app that routes everything to
  `index.php` answers **200** for a nonexistent path. Test the directory's soft-404 behaviour with a junk
  filename first; where it returns 200, a `404` for a sensitive path proves nothing and only `403` counts.
- **The FTP account home is not necessarily a docroot.** `.htaccess`, `.env` and stray `.php` files sitting at
  `/` are usually unreachable, because each vhost *directory* is a document root and nothing maps the account
  root. Test a root-level file against several domains before calling it exposed, and do not "fix" it as if it
  were served — the correct finding is "present on disk, not web-reachable".
- **A live `.env` on disk is not a live `.env` on the wire.** Apache applies a parent `.htaccess` recursively,
  so a root rule protects nested paths even when the child directory's own `.htaccess` lacks a copy of it.
  Always request the exact nested URL; a `403` there means protected, and "the child file has no `env` rule"
  is not evidence to the contrary.

## Auditing every vhost on the account (full-root sweep)

When the ask is "check every domain is secure" rather than "fix this one path", sweep the whole FTP root
instead of the domain you were alerted about. `scripts/audit_vhosts.py` does steps 2-5 below for one entry at
a time and writes a JSON per entry; run it once per directory found at `/`.

1. **Enumerate the root first** (`LIST -a` at `/`) and audit every entry, including non-domains: old archive
dirs, `ZZZ_OLD`-style folders, and `mysqlbackup`-style backup dirs are frequently the largest exposures and
nobody looks at them. Account-root *files* (`.htaccess`, `.htpasswd`, a stray `.php`) are a separate class — see
the docroot pitfall.
2. **Count per entry**: dirs, files, `.php`, then classify by risky extension (`.env .sql .sql.gz .dump .tgz
.zip .rar .bak .old .orig .swp .htpasswd .htacl .htgroup .my.cnf .netrc`).
3. **Scan for kit markers by content, not filename**: `oldyhub`, `ALLOWED_HOSTNAME`, `RECAPTCHA_ACTION`,
`VISIT_LOG_FILE`, plus the campaign-specific path tokens. A tree-wide count of zero is the strongest single
statement you can make about re-infection.
4. **Content-scan only the marked subset of PHP** (names starting `_`, or containing upload/debug/test/export/
admin/shell, or living under an upload dir). A full content scan of 9,000 files over FTP takes minutes per
domain and adds little once the sink classes are known; the subset finds the same handlers.
5. **Then probe HTTP per vhost, class by class**, not path by path guessed from one domain. `.env` and
`.htpasswd` should be 403, `.sql` 404 — verify on *each* vhost, because per-domain root `.htaccess` files
diverge and one domain will be missing a rule the others have.
6. **Resolve DNS for every vhost** before reporting. Vhosts on one account can live on different servers with
different capabilities: if `https://` times out while `http://` answers, that host has no TLS listener at all
and everything submitted through it travels in cleartext — usually a bigger real-world exposure than the file
sweep you were asked to do.

## Proving an exposure is closed (do this, not a directory 404)

- **A directory 404 does not prove the files inside are unreachable.** Test the exact file path, on several
  vhosts, with a ranged GET and check the magic bytes (`1f8b` for gzip). A site can deny `/db_backups/`
  while still serving `/db_backups/x.sql.gz`. Also try a `../` traversal (expect 400/404).
- **Sweep for backup archives by every extension that matters** — `.sql`, `.sql.gz`, `.dump`, `.zip`,
  `.tar.gz`, `.tgz`, `.7z`. A sweep matching only `.sql` reported "0 findings" on a directory that was
  actively serving eight `.sql.gz` database dumps. That is a false clean, and it is worse than no sweep.
- **Directory listing is usually the actual exposure path.** `Options -Indexes` at every domain root is
  frequently the highest-value single line in the file; browsable `/db_backups/`, `/config/`, `/node_modules/`
  are what turn a stored file into a published one.

## Deploy artifacts are not attacker files but carry the same risk

Webroot helpers left by CI — `_db_export_tmp.php`, `_db_restore_helper.php`, `_test_*.php`,
`cursor_test_sql.php`, `js-proxy*.php` — routinely embed plaintext DB credentials (sometimes the **root**
`admin` password), a `DROP DATABASE` path, or a token like `testtoken456`. They are published by the
site's own pipeline, so they come back on the next deploy. After every publish, grep the webroot for them;
quarantine by rename, and drive the permanent fix into the workflow (fail the deploy if any `_*`-prefixed
`.php` exists afterwards). Treat every credential they referenced as compromised and say so.

Same class: a `.env` in a webroot holding FTP host/user/password is a full-account takeover waiting for one
`.htaccess` overwrite. Delete a live one after saving a redacted copy; keep the secret-bearing file out of
the evidence folder.

## User-upload directories

Any `move_uploaded_file()` destination must have its own `.htaccess` denying script execution:
`<FilesMatch "(?i)[.](php[0-9]?|phtml|phar|pl|py|cgi|sh)$"> SetHandler none` + deny. Prefer this over editing the
app: it cannot break the feature. An extension check written as `substr($fname, -4)` accepts `evil.php.jpg`
and the app often writes the file *before* validating it, so the directory guard is the real control — note the
code-level fix as follow-up rather than claiming it is solved.

## When other agents share the account

On a fleet-shared hosting account the baseline moves under you: `.htaccess` grew 3,037 → 4,701 → 5,337 B and
whole backup directories were deleted mid-session by another seat. Re-read state before each conclusion, state
the timestamp of every measurement, and never report a directory as "present" or "blocked" from a reading more
than a few minutes old. A directory that appears in one root `LIST` and then answers `CWD` with
`550 Can't change directory ...: No such file or directory` minutes later was removed by another actor — record
both observations with their timestamps and raise it with the owner, rather than assuming your path, your
connection or your walk was at fault.

- **A CI deploy gate that says "DB connection failed" is usually a missing config file**

When the failure is a `1045` / `db:unavailable` and you cannot tell credential from host from schema, stop probing
from your workstation — shared-host grants are source-scoped, so every wrong guess fails identically and the test
cannot falsify anything. `references/on-server-db-probe.md` has the full recipe: recover the `*.bak-cred-*`
sibling, upload a status-only probe PHP over FTP, read the host's own `error_log`, check the schema, then repair
both the file and the generator.

Deploy workflows often upload files, then call an endpoint as a health gate and fail the job when the
response reports errors. Read the gate's source before touching CI: the real fault is frequently server
config, not credentials in the pipeline.

- **Check for the outside-docroot private config first.** Typical pattern (`db-config.php`): credentials come
  from `getenv('DB_USER')/getenv('DB_PASS')` or from a `*-db-private.php` resolved as
  `dirname(dirname(dirname(__FILE__)))` then `dirname()` once more. On a cPanel host the FTP root *is* the
  docroot, so that target sits above what FTP can reach.
- **Use the app's own fallback directory when the parent is unreachable.** Look for a second branch such as
  `$siteRoot . '/.movies-db-private/credentials.php'` guarded by `is_readable(.../.htaccess)`. Create that
  directory with a deny-all `.htaccess`, drop `credentials.php` returning `array('username'=>...,
  'password'=>..., 'tmdb_api_key'=>...)`, and the gate resolves it.
- **Derive the credential empirically, never by guessing.** If the DB test workflow passes but the site
  returns `FAIL: Connection returned null`, the secrets are right and only the file is missing. Write a
  candidate config, then probe the app's own tester (`api/test-db.php`) and switch candidates until it
  reports a real row count. Confirm with the actual gate endpoint returning `errors: 0` *before* re-running CI.
- **Sweep the deployed PHP for hardcoded keys** before concluding a key lives in CI secrets. App keys
  (TMDB, sync keys) are regularly literals in public endpoints — grep the downloaded source. Anything found
  there is published and must be flagged for rotation.
- **If the literal password has been rotated, everything using it 1045s — and that is not a grants problem.**
  Symptom: `1045 Access denied for user 'x'@'<ip>'` from CI, where the IP changes between failures, which
  invites the theory "the runner pool needs grants". Disprove it in one test from a host with ordinary
  outbound MySQL: connect with the *literal* credential, then with the *current* one. Same user, same host,
  same client, only the password differs ⇒ the committed literal is stale, grants are fine. Rotated
  passwords never look like an IP problem once tested this way; assuming otherwise sends you to cPanel for a
  grant change that changes nothing. Do the test with a pure-Python driver (`pip install pymysql`) and print
  only OK/FAIL plus `CURRENT_USER()` — never the password.
- **Disprove a grant problem in ONE query before touching grants: read `SHOW GRANTS FOR CURRENT_USER()`.**
  If the account is granted at `'%'`, every source IP is allowed, so `1045 Access denied for user 'x'@'<any-ip>'
  (using password: YES)` **cannot** be host scoping — it is a bad credential and the IP in the message is a decoy.
  Connect as that user from a host you know works, print `CURRENT_USER()` and the grant rows (never the password),
  and the whole "the runner pool needs grants" theory dies in one call. Do this before any cPanel grant change:
  adding a grant for an IP that was already covered changes nothing and leaves the real fault in place.
- **A secret pair shared by N workflows cannot serve two different database accounts.** When one endpoint needs
  the account that owns the data schema and another needs a different account, a single `DB_USER`/`DB_PASS` pair
  silently breaks whichever consumer loses the coin toss — and the damage is invisible because the overwrite
  happens in a merge, not in the code that uses it. Measured shape: one merge repointed a shared pair at the
  *events* credentials, and every endpoint expecting the *stocks* account (the one holding `rapid_signals`) went
  to `db:unavailable` while a sibling endpoint looked healthy. Give each account its own secret names, and when
  restoring a shared pair, enumerate its other consumers and say in the commit/comment which account they now get.
- **Confirm the target database actually contains the tables the endpoint queries** before repointing
  `DB_HOST`/`DB_NAME`. Two databases on one account can both authenticate while only one holds the schema
  (`ejaguiar1_stocks` had `rapid_signals` with 35,426 rows; `ejaguiar1_events` had no `rapid*` table at all).
  A "fix" that repoints an endpoint at the empty one turns a working deployment into a permanently-empty one,
  so verify with `SHOW TABLES LIKE '<prefix>%'` and a row count, and compare that count against what the
  endpoint's own JSON reports — matching numbers prove you are on the right database.
- **Deploy the credential from a repository secret, never from the file.** Generate the config at deploy time
  (a `printf` into `db_config.php` inside the runner workspace, uploaded with the rest of `api/*.php`) and pass
  the value to `gh secret set` on **stdin** so it never lands in shell history or in any output:

  ```python
  subprocess.run(['gh', 'secret', 'set', 'NAME', '-R', REPO], input=value,
                 capture_output=True, text=True)   # value never printed
  ```

  Then have the deploy step write the file from `${{ secrets.NAME }}`. If the secret is absent the step must
  warn and skip generation rather than upload a config with a stale fallback in silence — the endpoint will then
  fail for a reason that is readable from the gate's own output.

### Host quirks that masquerade as breakage

- **PHP 8.1+ made mysql[i] throw, so every `if ($result)` guard is dead code.** The default report mode is
  `MYSQLI_REPORT_ERROR|STRICT`, which raises `mysqli_sql_exception` on a failed query instead of returning
  `false`. Code written for the old behaviour (`$r = mysqli_query(...); if ($r) { ... }`) therefore never
  reaches its guard: a missing table or permission error becomes an uncaught fatal, and with
  `display_errors=0` the response is `HTTP 500, Content-Length: 0` — indistinguishable from a broken host.
  Fix with one line **before the connect**: `mysqli_report(MYSQLI_REPORT_OFF);`. Then the original guards do
  their job and the endpoint degrades (zeros, null timestamp) instead of dying. `@mysqli_connect` does not
  suppress this; neither does `try` around only the connect — the throw happens at the *query*.
- **PHP 5.2.17 on 50webs.** `http_response_code()` needs 5.4+, so endpoints calling it return **500 with an
  empty body** instead of 403 — and with `display_errors=0` you get no detail. A 500 there is not evidence of
damage. The same version line rules out **`__DIR__`** (5.3+): on 5.2 it is not a constant, so
  `file_exists(__DIR__ . '/x.php')` becomes the literal path `__DIR__/x.php`, is always false, and any
  `require_once` behind it silently loads nothing. Use `dirname(__FILE__)` in every PHP file that may run here —
  it is valid from PHP 4 on and behaves identically.
  The same version line also rules out the **short ternary `?:`** and **`??`** (both 5.3+): either one is a *parse*
  error on 5.2, and one parse error kills the **entire file** — every action of the endpoint, not just the function
  containing it — while the server still answers **HTTP 200 with an HTML `<b>Parse error</b>: syntax error, unexpected
  ':' ... on line N` body**. So a status-only check sees success and every JSON parser downstream blames the client.
  Read the response BODY, not the status, when vetting a deployed endpoint; and when a body names a line number,
  grep that file for `?:` and `??` before theorising about credentials. The repo's PHP-5.2 lint test may not cover
  this construct, so treat a green lint as no evidence either way.
  The rest of the 5.3+ set behaves the same way on that host and is just as invisible to a status check: a **closure**
  (`array_map(function($x){…})`) is `Parse error: syntax error, unexpected T_FUNCTION`, and a **namespaced name**
  (`\PDO`, `\Exception`) is `Warning: Unexpected character in input: '\' (ASCII=92) state=1` — both arrive as HTTP 200
  with an HTML body. Scan the whole endpoint directory before a deploy rather than the file you happen to be editing:
  grep for `\?:`, `\?\?`, `function\s*\(`, `\[` in array position, `__DIR__` and `\\[A-Z]`, and rewrite the hits in
  5.2 spelling (`$a !== false ? $a : ''`, a named function, `array()`, `dirname(__FILE__)`). One hit breaks every
  action of that file, not just the function it sits in.
- **One PHP file, many vhosts: extensions differ per vhost, so a version-tuned fix can be a regression.** Two
  domains on the same account and the same database answered differently — one `ok:true`, the other
  `db:"unavailable"` — because the second vhost's build has no `mysqli` at all, and the endpoint's own
  `function_exists('mysqli_connect')` guard was stating the truth. Make the shared file degrade instead of
  shipping per-vhost copies: when the host is old enough to have `ext/mysql`, define the handful of `mysqli_*`
  wrappers the code calls over the `mysql_*` functions, and guard every version-specific call
  (`if (function_exists('mysqli_report')) { mysqli_report(MYSQLI_REPORT_OFF); }`). An unguarded PHP-8-only call
  copied to a 5.2 host turns a working endpoint into a fatal, so guard before deploying, not after it 500s.
- **One deploy step that publishes the same file set to several hosts makes verification per HOST, not per file.**
  A single job can FTP `api/*.php` to a modern-PHP host and to a PHP 5.2 account in the same run, so a change vetted
  with one curl is unvetted on the other — and the 5.2 host answers **200 with a parse-error body**. Before calling a
  deploy good, list every host that step targets with its PHP version and its DB identity, then probe the same endpoint
  on each and compare the JSON *shape* plus `ok` (field counts legitimately differ — separate databases, e.g. 47 vs 37
  rows of the same table — so never compare counts across hosts). Two hosts sharing one endpoint will usually also need
  two different database users, which is how a "correct" credential for host A breaks host B; the fail-closed guard for
  that lives in `gha-workflow-remediation`'s secret rules.
- **When two vhosts share host/user/password/database and still disagree, diff the SQL, not the credentials.** An
  unbackticked `rank` (`SELECT rank, COUNT(*) FROM t GROUP BY rank`) is a syntax error on MySQL 8 where `RANK` is
  reserved, while the identical query with backticks works — same config, same data, zeros from one site and real
  counts from the other. On a PHP 5.x host the failure is completely silent (`mysqli_query` returns `false`, the
  `if ($result)` guard skips the block), so nothing appears in the response or the log. Backtick every identifier
  that is a keyword on the target server version, and make `curl`-ing every sibling vhost and comparing the JSON
  part of the verification step: divergence between sites pointing at one database is the fingerprint of a stale or
  older engine copy, not of a credential problem.
- **A config file that is uploaded but never included is a silent no-op.** Deploy pipelines happily `STOR`
  `db_config.php` next to the endpoint, print `Files deployed`, and change nothing, because the endpoint never
  referenced it (or referenced it through a construct its PHP version cannot evaluate). Verify by reading the
  endpoint source for the include **and** by running the file under the host's PHP level, not by confirming the
  upload succeeded.
- **Make endpoints fail parseably, never fatally.** `display_errors=0` turns any uncaught fatal into
  `Content-Length: 0`, which makes every downstream gate report “unparseable” with no cause. Emit JSON on every
  path: a `register_shutdown_function` that converts `error_get_last()` into `{"ok":false,"error":"fatal: …"}`,
  `function_exists('http_response_code')` guards, and an explicit check for the extension the code needs
  (`function_exists('mysqli_connect')`) before using it. Then a broken host states its own reason.
- **An `ok` field that is a literal is a false-success field.** `'ok' => true` written as a constant reports
  health on a host whose database is unreachable. Derive it (`'ok' => (bool)$conn`) and add a companion
  `'db' => 'connected'|'unavailable'`; a status endpoint is exactly the thing that must not lie. But deriving it
  from the connection is **necessary, not sufficient**: a connection to the *wrong* database is still
  `(bool)$conn === true`. Report the data next to the verdict — row counts and the newest timestamp — and treat
  `ok:true, db:connected` together with `total:0` / `last_updated:null` as a **failure**, because that is exactly
  what a healthy endpoint looks like after its config is repointed at an empty schema. Nothing else catches it:
  no annotation fires, no gate fails, and a freshness check that only rejects an explicit "Never" passes it.
  Prevention is the deploy gate above (compare the endpoint's own counts with a direct `COUNT(*)`), and detection
  is the paired reading of counts plus timestamp.
- **A 500 where a 403 belongs means the file is fataling before it validates anything.** An invalid
  credential is a free probe: send a deliberately wrong key to the same endpoint on both hosts. The
  healthy one answers `403` with a JSON body; a host answering `500` with zero bytes is dying during
  load, so the credential, the request and the client are all irrelevant. That single comparison
  localises a breakage to one deployment instead of the code.
- **The live copy is not the repo copy, even when the pipeline is green.** A file that was never
  added to the hotfix/deploy list keeps serving whatever revision was uploaded first, so the repo
  can hold a working version while the host serves one several revisions old. Before debugging
  source, compare the deployed bytes with the repo file (size first, then hash) — and treat a
  `N file(s) transferred` line as proof of what was uploaded, not proof of what is running.
- **The WAF returns 412 to Python `urllib`.** Requests with its default user-agent get `HTTP 412
  Precondition Failed`; the same URL via `curl` returns 200. Probe with curl, and treat a 412 as a tooling
  signal rather than a server fault.
- **A WAF challenge arrives as HTTP 200 with an HTML interim page, not a 4xx.** GoDaddy-class bot
  protection answers a datacenter/CI runner with `<title>One moment, please...</title>` plus a
  `window.location.reload()` on a five-second timer, while the same URL from a browser answers
  normally. Any client that parses JSON therefore fails with "did not return valid JSON" and blames
  the endpoint, when the request never reached the application. This is the same family as the 412
  above: the request is refused and the HTTP status does not say so. Three rules:
  (a) match the marker (`one moment, please`, `window.location.reload`, `cf-challenge`,
  `attention required`) and **retry with backoff** — the interstitial self-clears; (b) if it persists,
  fail with wording that distinguishes *host WAF blocked verification, upload succeeded* from a real
  PHP or JSON defect, because the FTP upload in the same job usually completed; (c) when a helper
  deliberately suppresses response bodies to keep a key out of logs, capture a truncated body and
  **redact `key=`/`token=`/`api_key=` values** instead of leaving the failure undiagnosable — the
  suppressed body is exactly what names the cause.

## Verification checklist before you report success

- [ ] Re-downloaded the file and counted the directives you removed (expect 0 of the target kind)
- [ ] Main site returns 200 with a body size close to the pre-change size
- [ ] Original bytes preserved as `<file>.bak-<purpose>-<stamp>` on the server, path stated in the report
- [ ] Control surface (cPanel panel, or the equivalent UI) re-read and confirmed empty/changed
- [ ] Remaining hostile artefacts named with paths and mtimes
- [ ] Fleet/peers checked for prior audit notes on the same objects (`agent-fleet-comms`)
