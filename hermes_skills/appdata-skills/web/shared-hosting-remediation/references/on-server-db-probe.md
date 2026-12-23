# Proving which database an endpoint can reach — from the server, not your desk

Use when a deployed PHP endpoint reports `ok:false` / `1045` / `db:unavailable` and you cannot tell whether the
credential, the host, or the schema is wrong. Everything here is measured from the hosting account itself, over the
FTP credentials you already have, so the answer is a fact rather than a guess.

## Why probing from your workstation is useless

Shared hosts grant MySQL by **source host** (`user@'localhost'`, `user@'1.2.3.4'`). Connecting from anywhere else
returns the *same* `1045 Access denied for user 'x'@'<your-ip>'` for a correct password and a wrong one alike, so:

- a failed outside test does **not** mean the password is wrong;
- every candidate you try fails identically, which makes "the credential must be lost" an unfalsifiable conclusion.

Only a probe running on the account can distinguish the cases. Do not escalate to the owner for a password before
you have run one — the credential is usually fine and something else is wrong.

## Step 1 — get the FTP credential without printing it

Read the secrets file on the fleet host over SSH and parse in-process; print only `user[:3]+'***'` and
`len(pass)`. Never echo the value into logs or chat.

## Step 2 — recover the last config that worked, before overwriting anything

Deploy pipelines on these hosts leave `*.bak-cred-<stamp>` siblings next to the file they overwrite, and they are
usually the only surviving record of the working credential:

```
RETR rapid_validation/api/rapid_signal_engine.php.bak-cred-20261125
RETR rapid_validation/api/run_validation.php.bak-cred-20261125
```

Compare the `DB_HOST` / `DB_USER` / `DB_PASS` / `DB_NAME` literals against the file currently deployed. A `.bak`
pointing at a *different host* than the live file is itself the finding.

## Step 3 — upload a probe that reports status only

```php
<?php
// TEMPORARY. Prints no credentials. Delete after use.
mysqli_report(MYSQLI_REPORT_OFF);            // PHP 8 throws otherwise, even with @
$user = '...'; $pass = '...'; $db = '...';
$out = array();
foreach (array('localhost', '<remote-db-host>') as $host) {
    $t0 = microtime(true);
    $c = @mysqli_init();
    $ok = @mysqli_real_connect($c, $host, $user, $pass, $db, 3306, null, 5);
    if ($ok) {
        $r = @mysqli_query($c, 'SELECT COUNT(*) FROM rapid_signals');
        $n = $r ? mysqli_fetch_row($r) : null;
        $out[] = array('host'=>$host,'ok'=>true,'rows'=>($n?(int)$n[0]:null),
                       'ms'=>round((microtime(true)-$t0)*1000));
        mysqli_close($c);
    } else {
        $out[] = array('host'=>$host,'ok'=>false,'errno'=>mysqli_connect_errno(),
                       'err'=>substr((string)mysqli_connect_error(),0,70));
    }
}
header('Content-Type: application/json');
echo json_encode($out);
```

- `STOR _dbprobe_tmp.php` at the account root (which on these accounts is the vhost docroot), `curl` it, then
  `DELETE` it and confirm it now 404s.
- Wrap each attempt so one failing host cannot abort the whole probe — a bare `foreach` over `mysqli_connect`
  dies on the first refusal under PHP 8 and returns an empty 500, which is the exact symptom you are debugging.
- Never pass credentials through `$_GET`; they land in access logs.
- Build the file with token replacement, not `%`-formatting: SQL like `LIKE 'rapid%'` collides with `%s` and
  raises `TypeError: not enough arguments for format string` before anything is uploaded.

A result like `[{"host":"localhost","ok":false,"errno":1045}, {"host":"<remote>","ok":true,"rows":35426,
"ms":239}]` settles it: the credential is valid, the host is wrong, and the fix is one string.

## Step 4 — read the host's own error_log over FTP

`display_errors=0` hides the cause in the HTTP response but not in the log. `RETR error_log` at the account root
(and any `api/error_log`) and read the last lines. This is faster and more accurate than reproducing the fault
locally, and it names the exact file and line of the fatal:

```
PHP Fatal error:  Uncaught mysqli_sql_exception: Table 'db.rapid_strategy_stats' doesn't exist
  in /home/<acct>/public_html/rapid_validation/api/rapid_signal_engine.php:91
```

## Step 5 — check the schema, not just the connection

`(bool)$conn === true` says nothing about whether the tables the endpoint queries exist there:

```sql
SHOW TABLES LIKE 'rapid%';
SELECT COUNT(*), MAX(created_at) FROM rapid_signals;
```

Two databases on one account can both authenticate while only one holds the schema. Compare the row count with
what the endpoint's JSON already reports — matching numbers prove you are on the right database, and a mismatch
means the deploy is pointed at the wrong one even though it "connected".

## Step 6 — repair, then prove the deploy reproduces it

Write the corrected file over FTP to restore service immediately, then fix the *generator* (workflow / deploy
step) and dispatch it, so the next scheduled run cannot undo your work. A manual FTP repair that the pipeline
reverts an hour later is not a fix. Verify after the dispatched run, not after your upload.

## Step 7 — make the sibling vhosts agree, then compare them

One database usually backs several domains, and the copies of the endpoint drift. After any repair, `curl` **every**
sibling and diff the JSON: identical counts/timestamps is the pass condition, and a site that answers `ok:true` with
zeros next to one that answers `ok:true` with real numbers is an older engine, not a credential fault.

Two failure shapes produce exactly that divergence:

- **An unbackticked reserved word.** `SELECT rank, COUNT(*) FROM rapid_strategy_stats GROUP BY rank` is a syntax
  error on MySQL 8 (`RANK` is reserved); the backticked version runs. On PHP 5.x the error is silent — `mysqli_query`
  returns `false`, the `if ($result)` guard skips, rankings read `0` — so nothing in the response or the `error_log`
  names it. Backtick identifiers that are keywords on the target server version.
- **A build without the extension the code uses.** `db:"unavailable"` on one vhost and `ok:true` on its sibling is the
  endpoint's own `function_exists('mysqli_connect')` guard reporting a real difference in the PHP build. Ship one
  file that runs on both: hold `ext/mysql` fallbacks behind that guard when the host is old enough to have it, and
  guard version-specific calls so a PHP-8-only line cannot fatal a 5.2 host:

  ```php
  if (!function_exists('mysqli_connect')) {
      function mysqli_connect($h, $u, $p, $db = '') {
          $link = @mysql_connect($h, $u, $p);
          if (!$link) { return false; }
          if ($db !== '' && !@mysql_select_db($db, $link)) { return false; }
          return $link;
      }
      function mysqli_query($link, $sql) { return @mysql_query($sql, $link); }
      function mysqli_fetch_assoc($r) { return mysql_fetch_assoc($r); }
      function mysqli_fetch_row($r)   { return mysql_fetch_row($r); }
      function mysqli_real_escape_string($link, $s) { return mysql_real_escape_string($s, $link); }
      function mysqli_error($link) { return mysql_error($link); }
      function mysqli_close($link) { return mysql_close($link); }
  }
  if (function_exists('mysqli_report')) { mysqli_report(MYSQLI_REPORT_OFF); }
  ```

Enumerate what to shim from the code itself — `re.findall(r'\b(mysqli_[a-z_]+)\s*\(', src)` — rather than writing a
complete compatibility layer. Rename the previous file to `<name>.bak-<stamp>` on each host before uploading, and
prove the result per host, not once.

## Pitfalls

- **`@` does not suppress PHP 8 mysqli exceptions.** Only `mysqli_report(MYSQLI_REPORT_OFF);` or a `try/catch`
  around the *query* does.
- **A probe that dies at the first host tells you nothing about the second.** Catch per host.
- **Do not leave the probe behind.** It contains a live credential; delete it and confirm a 404.
- **A stale `.env` on the account is not a working credential source.** `api/.env` looked authoritative (host,
  user, 32-char password) and its account `admin@localhost` answered 1045 — it was as outdated as the thing you
  are fixing. Test before you adopt.
- **Secrets can be *overwritten*, not just missing.** A merge that writes `gh secret set` values replaces whatever
  was there and GitHub keeps no history; check `gh secret list` timestamps against the moment a workflow broke to
  see whether the credential moved under you.
