#!/usr/bin/env python3
"""Explain cron lines in human terms - for dashboards that must not show a bare `*/3 * * * *`.

Handles GitHub Actions' 5-field form (min hour dom mon dow) and the 6-field form with a
leading seconds field. The counts and example times come from simulating a week, so the
phrase cannot drift away from what the runner actually does.

    python cron_explain.py "26 */3 * * *" "6-59/10 * * * *"
    >>> 26 */3 * * *      Every 3 hours at :26      UTC; 8 runs/day; e.g. 00:26:00, 03:26:00, ...
    >>> 6-59/10 * * * *   Every 10 minutes starting at :06   UTC; 144 runs/day; ...

Use as a module (cron_explain(expr) -> dict) when precomputing a data/*.json for a page.
"""
from __future__ import annotations

import datetime as _dt
import sys

DAY_NAMES = ["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"]
MONTH_NAMES = ["Jan", "Feb", "Mar", "Apr", "May", "Jun",
               "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]


def field_values(spec, lo, hi):
    """Expand one cron field into the set of values it matches."""
    out = set()
    for part in str(spec).split(","):
        part = part.strip()
        if not part:
            continue
        step = 1
        if "/" in part:
            part, _, step_s = part.partition("/")
            step = int(step_s)
        if part in ("*", "?"):
            a, b = lo, hi
        elif "-" in part:
            a_s, _, b_s = part.partition("-")
            a, b = int(a_s), int(b_s)
        else:
            a = b = int(part)
        out.update(range(a, b + 1, step))
    return out


def _ord(n):
    return "%d%s" % (n, "th" if 10 <= n % 100 <= 20 else {1: "st", 2: "nd", 3: "rd"}.get(n % 10, "th"))


def cron_explain(expr):
    """Return {expr, phrase, detail, per_day, times} for one cron line."""
    expr = " ".join(str(expr).split())
    fields = expr.split(" ")
    if len(fields) not in (5, 6):
        return {"expr": expr, "phrase": "unrecognised cron (%d fields)" % len(fields),
                "detail": "", "per_day": None, "times": []}
    if len(fields) == 5:
        sec_spec, min_spec, hour_spec, dom_spec, mon_spec, dow_spec = "0", *fields
    else:
        sec_spec, min_spec, hour_spec, dom_spec, mon_spec, dow_spec = fields
    try:
        secs = sorted(field_values(sec_spec, 0, 59))
        mins = field_values(min_spec, 0, 59)
        hours = field_values(hour_spec, 0, 23)
        doms = field_values(dom_spec, 1, 31)
        mons = field_values(mon_spec, 1, 12)
        dows = field_values(dow_spec, 0, 6)
    except (ValueError, TypeError):
        return {"expr": expr, "phrase": "unrecognised cron", "detail": "",
                "per_day": None, "times": []}

    all_min = min_spec in ("*", "*/1")
    all_hour = hour_spec in ("*", "*/1")
    all_dom = dom_spec in ("*", "*/1")
    all_mon = mon_spec in ("*", "*/1")
    all_dow = dow_spec in ("*", "*/1")
    sec_txt = ""
    if sec_spec not in ("0", ""):
        sec_txt = (":%02d" % secs[0]) if len(secs) == 1 else \
                  " (seconds %s)" % ", ".join(str(x) for x in secs[:6])

    # cadence
    if all_min and all_hour:
        cadence = "every minute"
    elif all_hour:
        if min_spec.startswith("*/"):
            cadence = "every %s minutes" % min_spec[2:]
        elif "/" in min_spec and "-" in min_spec:
            cadence = "every %s minutes" % min_spec.split("/")[1]
        elif len(mins) == 1:
            cadence = "every hour"
        else:
            cadence = "%d times an hour" % len(mins)
    elif hour_spec.startswith("*/"):
        cadence = "every %s hours" % hour_spec[2:]
    elif len(hours) == 1 and len(mins) == 1:
        cadence = "once a day"
    elif len(hours) == 1:
        cadence = "%d times a day" % len(mins)
    elif len(mins) == 1:
        cadence = "%d times a day (every %d h)" % (len(hours), max(1, 24 // len(hours)))
    else:
        cadence = "%d times a day" % (len(hours) * len(mins))

    # clock time
    if all_min and all_hour:
        when = ("at second%s %s" % ("s" if len(secs) > 1 else "", ", ".join(str(x) for x in secs[:6])))
    elif len(hours) == 1 and len(mins) == 1:
        when = "at %02d:%02d%s" % (sorted(hours)[0], sorted(mins)[0], sec_txt)
    elif len(hours) == 1:
        when = "at %02d:%s%s" % (sorted(hours)[0], "/".join("%02d" % m for m in sorted(mins)[:6]), sec_txt)
    elif "/" in min_spec and "-" in min_spec:
        when = "starting at :%02d%s" % (sorted(mins)[0], sec_txt)
    elif len(mins) == 1:
        when = "at :%02d%s" % (sorted(mins)[0], sec_txt)
    elif len(mins) <= 6:
        when = "at " + ", ".join(":%02d" % m for m in sorted(mins))
    else:
        when = ""

    # calendar qualifier
    cal = ""
    if not all_dow:
        if dows == set(range(0, 5)):
            cal = "Sun-Thu"
        elif dows == set(range(1, 6)):
            cal = "Mon-Fri"
        elif dows == {0, 6}:
            cal = "on weekends"
        elif len(dows) <= 3:
            cal = "on " + "/".join(DAY_NAMES[d] for d in sorted(dows))
        else:
            cal = "%d days a week" % len(dows)
    if not all_dom:
        if len(doms) == 1:
            cal = (cal + "; " if cal else "") + "on the %s of the month" % _ord(next(iter(doms)))
        elif len(doms) <= 4:
            cal = (cal + "; " if cal else "") + "on the " + ", ".join(_ord(d) for d in sorted(doms))
    if not all_mon:
        names = ", ".join(MONTH_NAMES[m - 1] for m in sorted(mons)) \
            if len(mons) <= 4 else "%d months" % len(mons)
        cal = (cal + "; " if cal else "") + "in " + names

    phrase = cadence + ((" " + when) if when else "") + ((", " + cal) if cal else "")
    phrase = phrase[0].upper() + phrase[1:]

    # simulate a week (Monday start, UTC) for counts and example times
    start = _dt.datetime(2026, 1, 5)
    times, total = [], 0
    for day in range(7):
        weekday = (start.weekday() + day + 1) % 7      # cron: 0 = Sunday
        if weekday not in dows:
            continue
        for hour in sorted(hours):
            for minute in sorted(mins):
                total += max(len(secs), 1)
                if len(times) < 8:
                    for sec in (secs[:2] if len(secs) > 1 else secs):
                        times.append("%02d:%02d:%02d" % (hour, minute, sec))
    seen, uniq = set(), []
    for t in times:
        if t not in seen:
            seen.add(t)
            uniq.append(t)
    per_day = total / 7.0
    if total and per_day < 1:
        rate = "%d runs/week" % total
    elif total % 7 == 0:
        n = total // 7
        rate = "%d run%s/day" % (n, "" if n == 1 else "s")
    else:
        rate = "%.1f runs/day" % per_day
    return {"expr": expr, "phrase": phrase,
            "detail": "UTC; %s; e.g. %s" % (rate, ", ".join(uniq[:4]) or "-"),
            "per_day": round(per_day, 2), "times": uniq}


if __name__ == "__main__":
    for arg in sys.argv[1:] or ["26 */3 * * *"]:
        r = cron_explain(arg)
        print("%-22s %-46s %s" % (arg, r["phrase"], r["detail"]))
