# Auditing a live paper-portfolio engine (MySQL)

Depth for rule 34. The engine is a running paper book — not a backtest — so the audit is a database read
against ground truth, and the two things that decide it are *is the resolver alive* and *what did the
benchmark do over the same window*.

## 1. Reach the database without ever handling the secret

The credential vault is a text file on the machine that owns the data, not on the workstation. Run the
query **where the vault is** and let only aggregates come back — the password then never enters the
agent's context, the transcript, or a commit.

Order that works on a Windows workstation against a Linux host:

1. **Find the real host and key.** `~/.ssh/config` may just be an `Include` pointing at a vendor bundle
   (an NVIDIA Sync install keeps `Host`/`Hostname`/`IdentityFile` in its own `ssh_config`). Read the
   include target rather than assuming `id_ed25519` exists.
2. **Pass native-style key paths.** A native `ssh.exe` will not translate an MSYS `/c/Users/...` path and
   reports `Identity file ... not accessible`, which reads like a missing key. Use `C:/Users/...`.
3. **Probe which line is the password by trying candidates and printing only the line number.** Never
   print the value, not even truncated:

```python
ok = None
for i in range(44, 80):            # the section around the host entry
    pw = lines[i-1]
    if not pw or len(pw) > 80: continue
    for user in ("<db_user>", "<alt_user>"):
        try:
            pymysql.connect(host=HOST, user=user, password=pw, database=DB, connect_timeout=5).close()
            ok = (i, user); break
        except Exception: pass
    if ok: break
print("matched line:", ok[0] if ok else "NONE")   # index only
```

4. **Write the script locally, `scp` it, run it by name.** A nested heredoc over ssh mangles f-strings
   with quotes (`SyntaxError: unexpected character after line continuation character`) and reports a
   bare `NameError: name 'NONE' is not defined` when an unquoted heredoc strips the quotes — both look
   like bugs in your data rather than in the transport.

## 2. Probe the schema; do not guess column names

Three price tables in one database used three different timestamp columns and two different close
columns. Guessing produced `Unknown column 'bar_date' in 'field list'` on every one.

```sql
SELECT column_name, data_type FROM information_schema.columns
WHERE table_schema = %s AND table_name = %s ORDER BY ordinal_position
```

Measured examples of the inconsistency to expect: `stock_ohlcv(symbol, timestamp, close)`,
`daily_prices(ticker, trade_date, close_price)`, `equity_daily_ohlcv(symbol, trade_date, close)`.

**Coerce every numeric value before comparing it.** Some NAV/price columns come back as `str` or
`Decimal`, and a bare `x > 0` then raises `TypeError: '>' not supported between instances of 'str' and
'int'` mid-report, after the query already succeeded:

```python
def f(x, d=None):
    try: return float(x)
    except (TypeError, ValueError): return d
```

## 3. The query set, in the order that answers the question

**Is the resolver alive?** — before any aggregate from a trade table:

```sql
SELECT status, COUNT(*) n, ROUND(AVG(return_pct),3), COUNT(exit_reason)
FROM <trades_table> GROUP BY status;
```

All rows `open`, `COUNT(exit_reason) = 0` and a zero average return means nothing has ever resolved and
the table is not evidence of anything.

**What did the market do over the same window?** — rebuild the benchmark from the price table, bounded to
the engine's own first and last snapshot dates:

```sql
SELECT trade_date, close_price FROM daily_prices
WHERE ticker=%s AND trade_date BETWEEN %s AND %s ORDER BY trade_date;
```

Report the index **and** a cash proxy. A down tape makes cash the binding benchmark.

**How is the cohort distributed?** — never the winner alone:

```sql
SELECT p.id, p.portfolio_key, p.model_id, p.risk_appetite, p.starting_nav,
       (SELECT nav_usd FROM nav_snap x WHERE x.portfolio_id=p.id ORDER BY asof_date DESC LIMIT 1) last_nav,
       (SELECT MIN(nav_usd) FROM nav_snap x WHERE x.portfolio_id=p.id) min_nav
FROM portfolios p;
```

Then compute median / p25 / p75 / positive-count / worst **in Python**, split by risk appetite, and
count portfolios whose final NAV is `<= 0` or whose return is below −100% (leverage with no liquidation
floor).

**Did TP/SL actually work?** — the exit mix, the resolved-pair hit rate, and gross expectancy against the
round trip:

```sql
SELECT exit_reason, COUNT(*) n, ROUND(AVG(pnl_pct),3) avg FROM picks GROUP BY exit_reason;
SELECT intrabar_status, COUNT(*) n FROM picks GROUP BY intrabar_status;   -- stop-first discipline
```

More `SL_HIT` than `TP_HIT` in the intrabar column is the *correct* signal — it means the resolver takes
the stop when a bar contains both levels.

**Was there a profit window, and is it still open?** — monthly, most recent first:

```sql
SELECT DATE_FORMAT(resolved_at,'%%Y-%%m') m, COUNT(*) n, ROUND(SUM(pnl_pct),1) tot,
       ROUND(AVG(pnl_pct),3) avg, ROUND(SUM(pnl_pct>0)*100.0/COUNT(*),1) wr
FROM outcomes WHERE pnl_pct IS NOT NULL GROUP BY m ORDER BY m DESC;
```

Note the escaping: inside a `pymysql` cursor that is already `%`-parameterised, a literal `%Y-%m` needs
`%%Y-%%m`.

## 4. Defect checklist for this class of engine

| Check | Signature of failure |
|---|---|
| Resolver alive | every row `open`, no `exit_reason`, `return_pct` 0 |
| Benchmark present | benchmark table has **0 rows** |
| Liquidation floor | final NAV `<= 0`, return below −100% |
| Metric guards | `max_dd` beyond −100%, `cagr` in the thousands of percent |
| Instrument validity | positions in quote indices (`^TNX`, `^TYX`) rather than tradeable proxies |
| Cost viability | gross expectancy per trade below the round trip |
| Regime dependence | one strong month followed by a collapse month, with no persistence test |
| Two sources | the analyst table the research programme reads is empty while a 76 M-row pick table exists |

## 5. The next probe this always implies

**Rank all N portfolios in the first half of the window, then measure the second half.** Persistence of
rank means the engine has skill; mean reversion means the winner was luck. It needs no new data, no
market feed, and no re-run of the strategy — which is why it should be the first thing proposed after a
cohort read, ahead of any further analysis of the same window.
