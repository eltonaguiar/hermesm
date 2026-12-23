# Changing a PHP endpoint in this repo (no local PHP, prod is the only runtime)

Several workflows here FTP-deploy a PHP file on a schedule (`meme-scanner-v2.yml` deploys
`findcryptopairs/api/meme_scanner_fixed.php` hourly), so **merging a PHP change is a production deploy
at the next tick** — state that cadence in the PR body and re-probe the endpoint afterwards.

## Lint it: download a portable PHP build, there is none on PATH

Version-pinned download URLs 404 after a while; list the releases directory and pick the current name.

```bash
curl -sL https://windows.php.net/downloads/releases/ \
  | grep -o 'php-8\.[0-9.]*-nts-Win32-vs[0-9]*-x64\.zip' | sort -u | tail -3
curl -sL -o php.zip https://windows.php.net/downloads/releases/<chosen>.zip
unzip -q php.zip -d php83 && php83/php.exe -v      # 34 MB, no install, no Apache needed
php83/php.exe -l path/to/changed.php              # rc 0 + "No syntax errors detected"
```

`php -l` is the direct analogue of `py_compile`: it catches the brace that your replacement quietly ate
before the file is deployed over a working endpoint.

## Unit-test one function from the patched file, not a copy of it

These files run their router at include time (`$_GET`, DB constants), so you cannot simply `include` them in a
test. Extract the function out of the *patched* file and run it in isolation — the test then exercises the real
code, and a copy-pasted body proves nothing.

```python
m = re.search(r'function normalizeKrakenPair\(\$pair\) \{.*?\n\}', open(p, encoding='utf-8').read(), re.S)
open('t.php', 'w').write("<?php\n" + m.group(0) + expectations_php)
```

Enumerate the cases the old code got wrong, not just a happy path. For a symbol/quoting helper that means the
inputs the previous implementation mangled.

## PHP 5.2 compatibility is a real constraint here

Files that advertise `php52_compatible` are linted on 8.x but must still parse on the host's ancient build:
no short array syntax `[]`, no closures, **no short ternary `?:`**, no `??`, no `[]`-indexing of a function call result, no typed
properties, and no `http_response_code()` (5.4+) unless wrapped in `function_exists()`. `md5`, `implode`,
`array_keys/array_values`, `preg_match`, `stripos`, `is_array` are all safe. Say which constructs you used if the diff touches
control flow.

**A file's own header claiming 5.2 compatibility is not evidence — it lies.** Scan the whole directory before you deploy it,
because the one offending line is enough to make the endpoint answer `Parse error` on the 5.2 host while it works fine on the
8.x host:

Do **not** inventory these with a plain grep. A grep is not string- or comment-aware, and on this codebase it over-reports by
an order of magnitude: a scan for short ternaries returned **25 in 11 files, of which 4 were real** — the rest were
non-capturing regex groups `(?:...)`, `https?:` inside URL patterns, and `(?:` inside `preg_match` strings. Four real defects
buried under twenty-one fakes get triaged as noise, and an "already compliant" verdict built on a grep is worthless.

Use the repo's own scanner (`tools/php52_lint.py`, with `tests/test_php52_lint.py`), which blanks comments and string bodies
before matching and reports `file:line` plus the rule:

```bash
python tools/php52_lint.py favcreators/docs/api live-monitor/api TORONTOEVENTS_ANTIGRAVITY
python tools/php52_lint.py --list-rules          # ?:, ??, [] literals, closure use(), ::class, finally, http_response_code, __DIR__, goto, namespace, trait
```

If you must hand-roll a scan, strip comments and **string bodies** first and keep the newline characters inside strings —
blanking a multi-line string wholesale collapses it onto one line and every later finding reports the wrong line number (it
sent one review to two harmless `'phone' => $row['phone'],` lines before the cause was obvious).

Run it over every file the deploy step will upload, not just the one you edited: a sibling can already be unparseable there and
nobody noticed because that host's endpoint is never called from CI.

Run it over every file the deploy step will upload, not just the one you edited: a sibling can already be unparseable there and
nobody noticed because that host's endpoint is never called from CI.

## A generated "5.2-safe" stub can be the parse error: quoted-heredoc backslashes are not escapes

The deploy writes stand-in files for endpoints that cannot run on the 5.2 host. Generated inside a **quoted** heredoc
(`python3 - <<'PYEOF'`), the Python source arrives verbatim — so a `"<?php\\n"` written in the YAML is a Python literal
backslash-then-n, not a newline. The uploaded "safe" file was then one long line of `<?php\nheader(\n...` and the host
answered exactly what a broken stub would:

```
Warning: Unexpected character in input: '\' (ASCII=92) state=1 ... on line 1
Parse error: syntax error, unexpected T_STRING
```

Every deploy re-broke it, while a sibling stub in the same block (written with a single `\n`) was fine — that
asymmetry is the tell that the problem is escaping, not FTP. Build generated PHP with an explicit newline constant and
assert the bytes:

```python
NL = chr(10)
proxy = NL.join(["<?php", "header('HTTP/1.1 503 Service Unavailable');", "echo json_encode(array(", "  'ok' => false,", "));", ""])
open(path, "w").write(proxy)
assert b"\\n" not in open(path, "rb").read()      # literal backslash-n would be here
```

`chr(10)` cannot be re-escaped by YAML, shell or a heredoc. Prove the result with the host's own parser before
uploading — `php -l` is enough for a stub, and it flags a `\n`-glued file immediately.

### `php -l` without a local interpreter: use the fleet host

When no PHP build is on this machine, copy the file to the Linux fleet host and lint it there:

```bash
scp -o BatchMode=yes <file> 192.168.2.52:/tmp/x.php && ssh -o BatchMode=yes 192.168.2.52 "php -l /tmp/x.php"
# "No syntax errors detected in /tmp/x.php"
```

That catches syntax only — it says nothing about runtime (see the mysqli/`mysqli_report` sections below).

### Keep the deploy's skip list and the lint's exclusions in lockstep — with a test

Once some files are stubbed instead of deployed, two mechanisms decide whether a file reaches the 5.2 host: the
deploy's `case "$filename" in ... esac` skip list, and the linter's exclusion set. Drift in either direction is
silent — a file deployed with 5.3+ syntax (parse error on the site) or a file nobody lints. Pin them equal:

```python
def test_exclusions_match_the_deploy_skip_list():
    wf = (root / ".github/workflows/torontoevent-deploy-live-monitor.yml").read_text()
    m = re.search(r'case \"\$filename\" in(.*?)esac', wf, re.S)
    deployed = set(re.findall(r"([a-z0-9_]+\.php)", m.group(1)))
    assert deployed == {Path(k).name for k in lint.NOT_DEPLOYED_TO_52}
```

Assert the **set of names**, not a count and not a substring: the first version of this test used a `\.php\|` pattern,
missed the last entry in the case list (it ends in `)` not `|`), and failed — which is the test doing its job. Prefer an
in-code exclusion set with a reason per file over a baseline file: a baseline of 237 accepted findings hides the next
new offender behind the same mechanism, and an existing "no baseline, scope must be clean" test will fail on it anyway.

While widening a linter's roots, also check the workflow's `paths:` filter — adding a directory to `DEFAULT_ROOTS`
does nothing for a PR that never triggers the job.

Constructs that are fatal on this host and are easy to miss: `?:`, `??`, `[]`, closures, `__DIR__` (5.3+),
`http_response_code()` (5.4+), `str_ends_with`/`str_starts_with` (8.0). A file whose scanner path is only reached on
successful data can carry an 8.0 function for months and still look healthy because the branch is never taken.

## Probe the live endpoint, before and after

`curl -s "https://<host>/<path>?action=stats"` (or whichever action is read-only) and record the numbers.
A read-only action is safe to call; a mutating one (`action=scan`, `action=deploy`) is also safe to call **once**
when the workflow itself calls it every ten minutes — but say so, and never loop on it.

Read `generated_at` / `last_scan` / count fields and compare them with the run log before drawing a conclusion:
a field that only advances on inserts will look frozen while the scanner works fine.

Do not read a suspiciously fast response as proof of a stub on its own. `elapsed_sec: 0.018` looks like a no-op,
but `fetchWithFailover`-style helpers cache for 300 s, so a call inside the TTL legitimately returns in
milliseconds. The stub evidence was the *content* (`coins_processed: 6` against a market of hundreds) plus
reading the code — check the cache path and the counts before naming a cause, or you will report a misdiagnosis
as a finding.

## A missing PHP extension becomes an EMPTY 500, and "unparseable" is the only symptom

Measured 2026-12-10 on `rapid_validation/api/*.php`. The workflow's status check printed
`Status response (unparseable): ` with nothing after the colon, and the run exited 1 without naming a cause. The live probe:

```
HTTP/1.1 500 Internal Server Error
X-Powered-By: PHP/8.3.37
Content-Length: 0
Content-Type: application/json
```

Cause: the script called `mysqli_connect()` and the host has **no mysqli extension**. That is a fatal `Error`, and with
`display_errors=off` the body is empty. Reproduce without the host by running the endpoint under any PHP build that
lacks the extension — `php -r 'var_dump(extension_loaded("mysqli"));'` tells you first:

```
php83/php.exe -r 'var_dump(extension_loaded("mysqli"));'      # bool(false) => usable as a test rig
php83/php.exe -d display_errors=1 -r '$_GET["action"]="status"; include "rapid_validation/api/rapid_signal_engine.php";'
# Fatal error: Uncaught Error: Call to undefined function mysqli_connect() in ...:31
```

So: `php -l` passing means nothing about whether the endpoint can run. Execute it.

### Correction (2026-12-10): on PHP 8 the empty 500 is usually `mysqli_report`, not a missing extension

The section above named "no mysqli extension" for `torontoevent.net`. That was wrong for that host: it runs PHP 8.3.37 **with**
mysqli. The real cause was PHP 8.1's new default, `MYSQLI_REPORT_ERROR|STRICT` — a **failed query throws** instead of returning
`false`, so every `if ($result)` guard in the file was skipped and a missing table (`rapid_strategy_stats`) killed the whole
response as an uncaught fatal: HTTP 500, zero bytes. `function_exists('mysqli_connect')` is `true` in that state, so the
"missing extension" hypothesis looks plausible and is not testable by `php -l`.

Check the extension **and** the exception mode separately:

```php
php -r 'var_dump(extension_loaded("mysqli"));'        // true => not an extension problem
```

Fix, which must be conditional because PHP 5.2 hosts have no `mysqli_report` at all:

```php
if (function_exists('mysqli_report')) { mysqli_report(MYSQLI_REPORT_OFF); }
```

### `rank` is a reserved word on MySQL 8 — the failures split by PHP version, not by data

Two sites read the **same** database and disagreed: one reported `rankings 13/36/22`, the others `0/0/0`. Cause: the older copies
queried `SELECT rank, COUNT(*) ... GROUP BY rank` without backticks. On MySQL 8 `rank` is reserved, the query errors, the guard
swallows it, and the counts stay zero — which reads like "this site has no strategies" rather than "this site's SQL is stale".
When sibling endpoints return different numbers from one database, diff the SQL text before diffing the credentials.

### Hosts here are PHP 5.2 and may have no mysqli at all — shim it, do not rewrite the engine

`findtorontoevents.ca` and `tdotevent.ca` run **PHP 5.2.17**; `tdotevent.ca`'s build has **no mysqli extension**, so its
`if (!function_exists('mysqli_connect'))` guard answered `db:"unavailable"` on a host that reaches the same database fine over
`ext/mysql`. A drop-in shim keeps one engine for every host — define the wrappers only when the real ones are missing, so hosts
with mysqli are untouched:

```php
if (!function_exists('mysqli_connect')) {
    function mysqli_connect($h, $u, $p, $db = '') { $l = @mysql_connect($h,$u,$p); return ($l && ($db === '' || @mysql_select_db($db,$l))) ? $l : false; }
    function mysqli_query($link, $sql) { return @mysql_query($sql, $link); }        // ext/mysql takes (query, link)
    function mysqli_fetch_assoc($r) { return mysql_fetch_assoc($r); }
    function mysqli_real_escape_string($link, $s) { return mysql_real_escape_string($s, $link); }
    // + fetch_row / affected_rows / error / connect_error / close
}
```

Syntax to keep out of these files entirely: `[]`, closures, `??`, `[]`-indexing a call result, typed properties.

### Host map and how to reach them

| Site | Host | PHP | Access |
|---|---|---|---|
| `torontoevent.net` | GoDaddy `132.148.176.163` | 8.3.37 | FTP creds in the fleet host's `~/dbpasses.txt`, block `GODADDY_FTP` |
| `findtorontoevents.ca` | 50webs `162.210.101.36` | 5.2.17 | FTP user `ejaguiar1`, password on line ~90 of the same file |
| `tdotevent.ca` | 50webs, same account | 5.2.17 | same as `.ca` |

`~/dbpasses.txt` is on the fleet host (`ssh eltonsgx10`), not locally: read the block into a variable, use it, never print it.

**GoDaddy grants MySQL by SOURCE HOST.** From anywhere else, `132.148.176.163:3306` answers
`Access denied for user '…'@'<your ip>'` for *every* credential, valid or not — so no amount of password testing from a laptop
settles a claim about those credentials, and a "the password must be lost" conclusion is unfalsifiable from there. Deploy a
temporary probe PHP (credentials embedded, it prints only `ok`/`errno`), read the verdict **from the server**, then delete it
and confirm it 404s. That single probe is what distinguished `localhost -> 1045` from `mysql.50webs.com -> ok, 35,426 rows,
239 ms` and closed the incident.

Hardening that makes the failure legible (no gate weakened):

- `rv_emit()` that always writes JSON, plus `register_shutdown_function` converting an uncaught fatal into
  `{"ok":false,"error":"fatal: …","at":"file:line"}`;
- `if (!function_exists('mysqli_connect'))` before connecting → `ok:false` + 503 with the reason;
- `http_response_code()` guarded by `function_exists()` with an `header('HTTP/1.1 401 …')` fallback — one host here
  reports it as an **undefined function**, and its unauthorised path was returning that fatal inside an **HTTP 200** HTML
  page, which every client reads as success;
- an `ok` field must be derived (`(bool)$conn`), never a hardcoded `true`. `status` was answering `ok:true` with
  all-zero counts on a host with no database — a false-success field in its own right.

## `php -r 'echo function_exists("x")?"yes":"no";'` lies — use `var_dump`

That one-liner returned `no` for a core function that definitely exists, and sent a whole line of reasoning the wrong way.
`var_dump(...)` / an explicit `if` is the reliable form when probing what a PHP build provides.

## A generated config file that nothing `include`s is a silent no-op

`torontoevent-rapid-validation.yml` writes `rapid_validation/api/db_config.php` with the GoDaddy `localhost` values and
its FTP step uploads it — and **neither endpoint referenced it**. Both hardcoded the shared host, so the deploy targeted
one database and the config file sat unused beside it, looking like configuration. Before trusting any "write config"
step, grep the consumer: `grep -c 'db_config' rapid_validation/api/*.php` = 0 was the tell. Fix shape:
`if (file_exists(__DIR__.'/db_config.php')) require_once …;` then
`$DB_HOST = defined('DB_HOST') ? DB_HOST : '<local default>';` so a deployment without the file is unchanged.

## Check the deploying run's sha before concluding your fix failed

A scheduled PHP deploy reports `conclusion: success` and "Files deployed" while shipping the OLD file, because its
checkout predates your merge. Measured: the 12:00Z run deployed fine and the endpoint was still an empty 500 at 12:03Z —
its `head_sha` did not contain the fix. Compare `actions/runs/<id>.head_sha` against your merge commit (or curl the file at
that sha) before re-diagnosing the endpoint, and state the expected next-run transition rather than claiming it early.

## A deploy-written config with the WRONG credential looks identical to a broken endpoint

Every DB endpoint on a site can 500 with an empty body while its sibling site answers 200 from the same code — that
is a per-site credential problem, not a code regression, and the deploy workflow is the only place that knows the
credential. `torontoevent-deploy-live-monitor.yml` writes `db_config.php` from `secrets.TORONTOEVENT_DB_USER/PASS`
with `'admin'` / `''` defaults, so a stale or truncated secret deploys a file that cannot connect and nothing says so.

Make the deploy log the shape of the credential, never the value:

```python
print(f"db_config.php written for {site}: user={db_user!r} pass_len={len(db_pass)}")
if not db_user: print("::error title=DB_USER is empty::the site will 500 on every DB endpoint")
if not db_pass: print("::error title=DB_PASS is empty::the site will 500 on every DB endpoint")
```

Password *length* is the discriminator: two candidate values for one account almost never share a length, so
`pass_len=13` against a known-21-character password is proof of the wrong secret without ever printing it (GitHub
masks secret values in logs, so `user='***'` is expected and still tells you the secret exists). Pair it with an
endpoint that returns the errno — `503 {"ok":false,"error_code":1045}` — and one dispatched run settles
"wrong password" vs "wrong host" vs "code bug".

Dispatching the deploy workflow on your branch (`gh workflow run <wf> --ref <branch>`) is the fastest way to get
that evidence: it deploys the same files production gets and its own verify step probes the live URLs.

**One step, two hosts, two different accounts — so one secret name cannot serve both.**
`torontoevent-deploy-live-monitor.yml` reads `TORONTOEVENT_DB_*` for the GoDaddy site (localhost DB, cPanel user) and builds
the 50webs config from `DB_PASSWORDS_JSON` instead. Writing the 50webs username into `TORONTOEVENT_DB_USER` therefore cannot
fix the `.ca` site — it only publishes a GoDaddy config that answers `503 {"error_code":1045}`, and the next scheduled deploy
takes it live. Guard the generator so the overwrite fails the deploy instead:

```python
if db_user in ('ejaguiar1_stocks', 'ejaguiar1_sportsbet', 'ejaguiar1_memecoin'):
    print(f"::error title=TORONTOEVENT_DB_USER holds the 50webs identity::{db_user} is the wrong account for this host")
    raise SystemExit(1)
```

That converts a silent repoint into a red run that names the cause. The same shape applies to any deploy that writes per-site
credentials from secrets shared by more than one site: assert the identity, not just the length.

### Test a shared-host credential from off-host only to separate 1045 from a host denial

`mysql.50webs.com` grants by user (not by source IP), so a laptop can validate it directly:

```python
import pymysql   # pip install pymysql; pure Python, no client binary needed
pymysql.connect(host="mysql.50webs.com", user="ejaguiar1_stocks", password=pw, database="ejaguiar1_stocks", connect_timeout=15)
```

`1045 Access denied for user 'x'@'<my ip>'` is then a real credential verdict, and the old `admin`/`root` placeholders
fail the same way for every password — which is how you prove a default is not a valid account anywhere in the
fleet. GoDaddy is the opposite case (source-host grants): from anywhere but the host, **every** credential answers
1045, so only an on-host probe decides, as above.

## Do not re-file the hardcoded credentials as a new finding

These two files contain DB credentials and an API key literal, and that exposure is **already ratcheted**:
`.github/workflows/literal-secret-ratchet.yml` freezes a baseline ("158 times across 58 files… awaiting user approval since
April") and fails on additions. Grep first — `git grep -l` on the literal hits 567 files — or you will file a duplicate
security issue for a tracked decision.

## Pitfalls specific to these endpoints

- **One cache path shared by every caller.** `$cacheFile = sys_get_temp_dir() . '/x_cache.json'` is keyed by
  nothing, so whichever caller runs first poisons the other for the whole TTL — the small payload (a single
  ticker) is served to the code that expects the full market, silently truncating results. Key it with
  `md5(implode('|', $urls))` (plus the names) so each request set has its own file.
- **`str_replace` with an array is not positional.** `str_replace(array('XBT','ZUSD','USD','USDT','X'), '', $pair)`
  strips the letter `X` from anywhere (`XRP`→`RP`, `XLM`→`LM`) and removes `USD` before `USDT`
  (`PEPEUSDT`→`PEPET`). Anchored regexes for the quote suffix and a single leading prefix are the correct shape;
  test a ticker that starts with `X` as well as one that does not.
- **A keyed symbol returned under a different name than requested.** Requesting `pair=XBTUSDT` and then reading
  only `$data['result']['XXBTZUSD']` leaves the value at zero, which reads as "market flat" forever. Resolve
  whichever key the provider actually returned.
- **`action=` endpoints are usually key-gated.** An unauthorised call answers `{"ok":false,"error":"Invalid key"}`
  with HTTP 200 in the body; a step that pipes through `|| true` and prints only `ok` reports that as fine.
- **A hardcoded `action=snapshot`-style branch returning `ok` without doing anything** is the same false-success
  class as a stub scanner: check the action does work, not that it answers.
- **`continue-on-error: true` on the FTP deploy step** means a failed upload leaves the old PHP serving traffic
  while the job renders green — verify the deployed file's behaviour on the live URL, not the step's colour.
- **`ok: true` is not evidence the scan was recorded.** The insert is typically guarded
  (`$db = getDB(); if ($db) { $stmt->execute(...); }`) and the function still returns `ok => true`, so a
  database that cannot authenticate produces a permanently "successful" scanner that writes nothing. Return a
  `db_recorded` boolean in the payload — then one curl distinguishes "scanned nothing" from "scanned and lost it".
- **Two endpoints can read and write different table families.** A `*_fixed.php` variant that inserts into
  `x_signals`/`x_scan_log` while the stats action reads `mc_winners`/`mc_scan_log` will never agree, and neither
  side looks broken. Compare the `INSERT INTO` targets in the writer against the `FROM` targets in the reader
  before theorising; a live `action=stats` answering a SQL error (`Unknown column 'status'`) means the writer's
  tables were never provisioned in that database, which no credential change can fix. Prefer pointing the
  workflow at the endpoint that owns the tables the stats step reads.
- **`getenv()` alone is often the wrong credential path.** The working sibling endpoint here resolves through a
  helper that falls back to reading `.env` files beside the script and up to six parent directories (plus a
  `live-monitor/api/.env` variant). A port that uses only `getenv()` gets the default placeholder password and
  fails to authenticate while the sibling works fine — copy the whole lookup, and keep the PHP 5.2 construct
  limits in mind when porting it.
- **`RESULT=$(curl -s ...) && break` never falls back.** `curl -s` exits 0 on an HTTP error too, so a fallback
  loop of endpoints breaks on the FIRST one and the body (`{"ok":false,...}`) is parsed as the answer. Break on
  content instead: `case "$RESULT" in *'"ok":true'*) break ;; esac`. The same shape hides in any step that
  treats curl's exit status as the endpoint's verdict.
