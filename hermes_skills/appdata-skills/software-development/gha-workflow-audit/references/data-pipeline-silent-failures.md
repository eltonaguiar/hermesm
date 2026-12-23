# Silent failures in data pipelines behind a green workflow

A workflow's conclusion describes the process, not the output. These are the shapes where a data
module produces nothing (or the wrong universe) while every step exits 0.

## 1. Upstream library changed its output shape

Symptom in a green log:

```
[portfolio_optimizer] WARNING:   Failed to fetch returns: 'Adj Close'
[portfolio_optimizer] ERROR: Cannot fetch historical returns
[transfer_entropy] ERROR: Data fetch failed: 'Adj Close'
```

Mechanism: `yfinance` >= 0.2.51 defaults to `auto_adjust=True`, so `yf.download()` returns `Close`
and **no** `Adj Close`. Code doing `data['Adj Close']` raises `KeyError`, the surrounding
`except Exception` logs a warning, and the function returns `None`/`{}` — the run still concludes
success and the module is dead for weeks.

Rules:

- **Read the exception text as data.** `'Adj Close'` in the message is the missing key, not a
  network error. Fix by feature-detecting: `fields = data.columns.get_level_values(0) if
  isinstance(data.columns, pd.MultiIndex) else data.columns` then `price_field = 'Adj Close' if
  'Adj Close' in fields else 'Close'`. Grep the repo first — a sibling module usually already has
  the correct fallback to copy.
- **Never `except Exception: return None` around a fetch+parse block without surfacing a field.**
  Prefer returning the reason (`{'error': repr(e)}`) or logging at ERROR so the audit can see it.
- **Library-default changes are not version-pin problems.** Pinning hides the defect elsewhere;
  accept both shapes.

## 1b. Same shape change, different casualty: scalar extraction from a MultiIndex frame

A MultiIndex outcome breaks **some** call sites and leaves others working, so a module can be
half-dead and still look healthy.

```python
current_vix = float(vix['Close'].iloc[-1])          # vix['Close'] is a 1-column DataFrame
                                                    # -> .iloc[-1] is a Series -> float() raises
closes = df['Close'].values.flatten()               # unaffected: flatten() collapses the 2-D array
```

The raise is caught by a broad handler and demoted to a log line:

```
[regime_detector] WARNING: VIX fetch failed: float() argument must be a string or a real number, not 'Series'
[regime_detector] WARNING: Yield curve fetch failed: float() argument must be ... not 'Series'
```

Here that silently disabled the VIX level, the VIX regime **and** the 10Y-2Y spread — an entire macro
overlay — for weeks, because the workflow stayed green.

Rules:

- **After any library shape change, audit every `df['Field']` expression by how it is CONSUMED**, not by
  whether it exists: scalar (`float(...)`, `.iloc[-1]` compared to a number), Series arithmetic, or
  `.values.flatten()`. Only the first class breaks, and only the first class is invisible if a broad
  `except` is nearby.
- **One unwrapping helper, used everywhere**:
  `close = df['Close']; close = close.iloc[:, 0] if getattr(close, 'columns', None) is not None else close;
  return pd.Series(close).dropna()`. Duplicating the branch at each site guarantees the next call site
  regresses.
- **Prove the shape, then the value**: print `df.columns.nlevels`, `type(df['Close'].iloc[-1]).__name__`
  (expect `Series` — that IS the failure), then the helper's length and last value. Then verify a second
  consumer of the same shape (e.g. both legs of a spread) so the fix is not one-site.
- **Grep first-party `WARNING` lines too.** A caught-and-demoted hard failure logs at WARNING, so an audit
  that only searches `ERROR`/`Traceback` misses whole dead modules. Restrict to lines carrying the
  module's own logger prefix (`[<module>] WARNING:`) so genuinely-benign dependency warnings do not flood
  the finding list.

## 2. Coverage filter over a union calendar

After the column fix, the next dispatch still produced nothing:

```
Fetching data for 15 tickers...
Got 364 days of returns for 2 tickers
ERROR: Need at least 3 tickers with valid data
```

Mechanism: `yf.download` **unions** the calendars of every symbol. A basket of 24/7 crypto plus
weekday equities yields a 365-day index; each equity column is missing the ~104 weekend rows,
i.e. ~31% NaN, so `valid = prices.columns[prices.notna().sum() > len(prices) * 0.8]` throws away
the entire equity universe. Only the crypto columns survive.

Rules:

- **Filter the calendar before the completeness filter**, not after:
  `if hasattr(prices.index, 'dayofweek'): prices = prices[prices.index.dayofweek < 5]`.
- **Do not "fix" this by lowering the coverage threshold or forward-filling.** Both fabricate
  observations; dropping weekend rows (where the equity has no observation anyway) does not.
- Ask which universe the analysis is for. For a cross-asset *daily* study, business days are the
  correct universe; for intraday crypto it would not be.

## 3. Verify with the real function, not a reimplementation of your patch

Retyping the fixed expression into a test proves nothing about the file that ships.

Recipe:

1. Import the module from the patched worktree (`sys.path.insert(0, '<worktree>/scripts')`).
2. Replace its module-level client with a fake that returns **genuinely shaped** output
   (`po.YF_AVAILABLE = True; po.yf = FakeYF(fields)` where `FakeYF.download` builds a real
   `pd.DataFrame` with a `MultiIndex` of `(field, ticker)`).
3. Call the real entry point (`po.fetch_historical_returns([...])`,
   `te.run_transfer_entropy()`) and assert on counts, not on "no exception":
   previously `None` / `{}` → now `2 tickers x 119 rows` / `15 tickers, 210 pairs`.
4. Run the case that reproduces production (mixed 24/7 crypto + business-day equities), not just
   the happy path.
5. Then prove it in the real pipeline: `gh workflow run <file> --ref main`, and grep the run log
   for the old error string (expect 0 hits) plus the new counts.

The same pattern works for PHP endpoints (`php -l` + a canned payload) and for cache logic
(a local HTTP server serving two different bodies so you can prove two cache keys).

## 4. "Access denied" (MySQL 1045): ask the server, do not infer the grant from the error text

```
mysql.connector.errors.ProgrammingError: 1045 (28000): Access denied for user 'u'@'13.71.231.37'
```

A changing client IP across runs was read here as "the account is granted per-host, so only a
server-side `GRANT ... TO 'u'@'%'` can fix it." **That inference was wrong**: the grant was already
`@'%'` and the real cause was a module sending a hardcoded legacy password. Never conclude grant
scope from the message — the message looks identical either way.

Two server-side facts settle it before any hypothesis:

```sql
SELECT USER(), CURRENT_USER();   -- CURRENT_USER() is the grant that actually matched
```

- `CURRENT_USER() = u@%` → not host-scoped; a per-IP grant is **not** the fix, stop asking for one.
- `CURRENT_USER() = u@172.x.y.z` → genuinely host-scoped; only then is an IP grant the lever.

Then compare the rejected host in the error against the caller's independently measured egress IP
(`curl -s https://ifconfig.me`, or Cloudflare `trace` `ip=`):

- **Same address** → the host reached the server and was authorised at the network level, so the
  credential is wrong. A firewalled host cannot normally complete a login attempt at all.
- **Different or private address** (`10.x`) → something rewrites the path (NAT/proxy/split-horizon);
  the network question is back open, and the grant check above applies.

The usual real cause lives in code, not the DB:

```python
"password": os.environ.get("MY_DB_PASSWORD", "legacy-hardcoded-default")
```

where **no workflow exports `MY_DB_PASSWORD`**, so the literal is used for ever and the failure is
indistinguishable from a server rejection. One command proves it — `git grep -n 'MY_DB_PASSWORD'
origin/main -- .github/workflows` returning nothing means the default is always the value. Then read
the sibling module: one in the same family often already resolves the consolidated secret
(`SPORTS_DB_PASSWORD` → `DB_PASSWORDS_JSON["<key>"]` → legacy default) and should be copied, not
reinvented.

Get these facts by dispatching a probe rather than reasoning from logs: `workflow_dispatch` only,
running on a fixed-IP self-hosted runner when one exists (it separates "this host" from "GitHub
egress"), printing egress IP, what the host resolves to, TCP reachability, then `USER()` /
`CURRENT_USER()` on success or the raw server error on failure — plus one independent login per
candidate secret, printing only OK/FAIL. Remember the probe's own `success` conclusion proves
nothing; read its output lines.

Report the halves separately: a credential no workflow supplies is a code fix; a genuinely
host-scoped grant is owner-action (quote both observed IPs). Never hardcode a runner IP.

## 5. Upstream API rejects the request — read the body, then replay it verbatim

Symptom in a green run, every hour for weeks:

```
[pm-sync] HTTP error: HTTP Error 406: Not Acceptable
```

A 406 looks like bot-blocking / geo-blocking, so the tempting conclusion is "the runner's IP is refused" —
which is unfixable from the repo. It was wrong. The response **body** said exactly what to do:

```json
{"error":"gzip_required","hint":"send the header Accept-Encoding: gzip. /events and /events/keyset
 pages with limit above 50 are served compressed only."}
```

Mechanism: the client sent no `Accept-Encoding` (Python's `urllib` sends `identity`) and could not have
decompressed anyway, and the request asked for `limit=500` — above the vendor's compression-required
threshold. A limit sweep made it obvious: `1/5/50` → 200, `100/200/300/500` → 406.

Rules:

- **Print the error body, not just the exception.** `HTTPError` objects carry a readable body; almost every
  well-run API puts the actionable hint there. A status code alone routes you to the wrong subsystem.
- **The same status code can mean two different things, and the library's exception string hides which.**
  FRED answers HTTP **400** for both a missing key (`"Variable api_key is not set."`) and an unregistered one
  (`"The value for variable api_key is not registered."`); `requests` renders both as
  `400 Client Error: Bad Request for url: …`, so five weekly failures were indistinguishable in the log and
  looked like one code defect. Append the vendor's `error_message` to your own log line (`resp.json()` inside
  the `except`, falling back to the first 200 chars of `resp.text`) so the NEXT run names the cause instead of
  requiring a manual probe. Distinguishing "absent" from "rejected" also tells you which side owns the fix:
  a missing env var is your workflow, a rejected one is a rotation task for the owner.
- **Replay the exact request (path + all query params + headers) before blaming the environment.** A probe
  at `?limit=1` returned 200 and nearly "confirmed" the runner-IP theory; the production URL reproduced the
  406 from a laptop. Scale a probe UP to production values, never down.
- **Fix in the client, in one place:** advertise the encoding, decompress on `Content-Encoding: gzip`, and
  keep the failure path honest — add `OSError` to the caught set so a corrupt compressed body degrades like
  any other network error instead of raising past the handler.
- **Verify with the real function against the live API**, and quote before → after counts:
  `_http_get_json(<exact url>)` → `100 events` (was `None`), `fetch_...(limit=500)` → `44 signals` (was `0`).
  Then let the next scheduled run confirm; note the cron time if the run predates the merge.

## 5b. The call succeeds, but an array field arrives as a JSON *string*

Once the request is accepted, the next trap is type: some vendor APIs encode list fields as
strings, so the payload parses and the failure is silent.

```python
market["outcomes"] == '["G2", "NIP"]'      # a str, not a list
market["outcomes"][0] == '['                 # first CHARACTER
```

Downstream that produced `Will [ beat G2?` in every generated record, and the array field in the
output carried the raw string. The tell is a stray punctuation character at the start of every
synthesised string — if all N records share the same malformed prefix, you are indexing a string.

Rules:

- **Normalise list fields at the boundary**: `json.loads` when the value is a `str`, then require a
  `list` (`return value if isinstance(value, list) else []`). Do this once, where the payload enters,
  not at each use site.
- **Validate synthesised display text against the entities it names.** Deciding "outcome A beats
  outcome B" pairs the vendor's outcome label with your own team names, and the two disagree often:
  nickname vs full name (`Vikings` vs `Minnesota Vikings`) or a non-head-to-head market
  (`outcomes ["Yes","No"]`). Require a real match (substring both ways) before composing the
  sentence, otherwise fall back to the vendor's own question text. Without this you emit
  `Will Vikings beat Minnesota Vikings?` and `Will Yes beat Gukesh?` — plausible-looking, useless data.
- **Assert on the whole batch, not one sample**: `signals: 45 | questions containing '[': 0 | questions
  repeating a team: 0`. A single spot-check passed while 44 records were still wrong.

## 6. Reporting shape

- Separate **code-fixed and verified** from **blocked on the owner** (grants, data availability).
- Quote the before → after numbers from the *production* run; a local stub proves the logic, the
  dispatch proves the deployment.
- If a module still produces nothing after your fix, say so in the same message rather than
  letting "PR merged" imply "module works".
