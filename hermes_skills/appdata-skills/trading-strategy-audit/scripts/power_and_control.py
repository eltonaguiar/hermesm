"""Gate power and positive control, stdlib only.

Answers the two questions rule 24 of SKILL.md demands before any
"0 of N pass" verdict means anything:

  --mde      how small an effect can this sample even resolve?
  --control  inject a KNOWN effect and check the gate recovers it

The control is the important half. A gate can be perfectly unbiased and
still blind: recovering an injected alpha to two decimals while failing to
call a 3%/yr effect significant is the normal, measured outcome at 30 years
of daily data, and it reframes "every strategy failed" as a statement about
power rather than about markets.

Usage:
    python power_and_control.py --mde
    python power_and_control.py --control --symbol SPY --inject 0,1,2,3,10
"""
import argparse
import datetime
import json
import math
import ssl
import urllib.request

UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/157.0.0.0"}


def mde(vol, years, t=2.0):
    """Smallest mean annual return distinguishable from zero at t standard errors."""
    return t * vol / math.sqrt(years)


def years_for(vol, effect, t=2.0):
    """Sample length needed for `effect` to reach t standard errors."""
    return (t * vol / effect) ** 2


def ci95(mean, vol, years, z=1.96):
    se = vol / math.sqrt(years)
    return mean - z * se, mean + z * se


def fetch_monthly(symbol="SPY"):
    """Month-end adjusted closes from Yahoo. Returns (prices, labels)."""
    url = ("https://query1.finance.yahoo.com/v8/finance/chart/%s"
           "?range=max&interval=1d&events=div%%2Csplit" % symbol)
    ctx = ssl.create_default_context()
    ctx.check_hostname = False
    ctx.verify_mode = ssl.CERT_NONE
    req = urllib.request.Request(url, headers=UA)
    raw = urllib.request.urlopen(req, timeout=40, context=ctx).read().decode()
    res = json.loads(raw)["chart"]["result"][0]
    bucket = {}
    adj = res["indicators"]["adjclose"][0]["adjclose"]
    for ts, px in zip(res["timestamp"], adj):
        if px is None:
            continue
        d = datetime.datetime.fromtimestamp(ts, datetime.UTC).date()
        bucket[(d.year, d.month)] = float(px)
    keys = sorted(bucket)
    return [bucket[k] for k in keys], keys


def show_mde(vols=(0.10, 0.15, 0.20), horizons=(2, 3, 5, 10, 20, 44)):
    print("Minimum detectable mean annual return, t = 2")
    print("  %-8s %s" % ("years", "".join("%-11s" % ("vol %.0f%%" % (v * 100)) for v in vols)))
    for yrs in horizons:
        row = "".join("%-11s" % ("%.1f%%/yr" % (mde(v, yrs) * 100)) for v in vols)
        print("  %-8d %s" % (yrs, row))
    print("\nYears needed for a given effect to reach t = 2, at 15%% vol")
    for eff in (0.01, 0.02, 0.03, 0.05):
        print("  %-9s %.0f years" % ("%.0f%%/yr" % (eff * 100), years_for(0.15, eff)))
    print("\nRead this before writing 'X failed'. Below the MDE, a null is a blind spot.")


def run_control(symbol="SPY", inject=(0.0, 1.0, 2.0, 3.0, 10.0)):
    px, keys = fetch_monthly(symbol)
    n = len(px) - 1
    rets = [px[i + 1] / px[i] - 1 for i in range(n)]
    mean = sum(rets) / n
    # Demean so the 0% injection is a TRUE null rather than 0% + market drift.
    demeaned = [r - mean for r in rets]
    sd = (sum((r - sum(demeaned) / n) ** 2 for r in demeaned) / (n - 1)) ** 0.5
    vol = sd * math.sqrt(12)
    years = n / 12.0
    print("%s: %d months (%.1f years), demeaned monthly vol -> %.2f%% annualised"
          % (symbol, n, years, vol * 100))
    print("MDE at t=2: %.2f%%/yr\n" % (mde(vol, years) * 100))
    print("  %-13s %-13s %-9s %-8s %-22s %s"
          % ("injected/yr", "recovered/yr", "SE", "t", "95% CI", "significant?"))
    for pct in inject:
        drift = (pct / 100.0) / 12.0
        series = [r + drift for r in demeaned]
        m = sum(series) / n
        se = sd / math.sqrt(n)
        t = m / se if se else 0.0
        lo, hi = ci95(m, vol, years)
        print("  %-13s %-13s %-9s %-8s %-22s %s"
              % ("%.2f%%" % pct, "%.2f%%" % ((m * 12) * 100), "%.2f%%" % (se * 12 * 100),
                 "%.2f" % t, "[%+.1f,%+.1f]" % (lo * 100, hi * 100),
                 "Yes" if abs(t) >= 2 else "No"))
    print("\nExact recovery + silent null = the gate is UNBIASED.")
    print("Small effects still 'No' = the gate is BLIND. Both can be true at once.")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--mde", action="store_true")
    ap.add_argument("--control", action="store_true")
    ap.add_argument("--symbol", default="SPY")
    ap.add_argument("--inject", default="0,1,2,3,10")
    a = ap.parse_args()
    if a.control:
        run_control(a.symbol, tuple(float(x) for x in a.inject.split(",")))
    else:
        show_mde()


if __name__ == "__main__":
    main()
