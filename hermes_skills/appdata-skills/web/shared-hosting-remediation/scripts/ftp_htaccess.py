#!/usr/bin/env python3
"""Back up, transform and safely re-upload a docroot .htaccess over FTP.

Every mutating run: read -> backup to <remote>.bak-<purpose>-<stamp> -> transform ->
assert -> upload (binary) -> re-download verify -> probe URLs -> auto-restore on failure.

The credential file holds two lines:
    user:<user>
    pass:<password>
Copy it from the host's own secrets file. Never echo it; this tool prints only lengths.

Examples
--------
  # profile a list before touching it (read-only)
  ftp_htaccess.py --host HOST --creds creds.txt dump

  # remove every deny line except the ones you classified as worth keeping
  ftp_htaccess.py --host HOST --creds creds.txt strip-deny \
      --keep keep_ips.txt --probe https://example.com/

  # add Apache 2.4 block rules for specific addresses
  ftp_htaccess.py --host HOST --creds creds.txt block \
      --ips 198.240.99.2,168.151.97.177 --probe https://example.com/
"""

import argparse
import collections
import datetime
import ftplib
import io
import re
import ssl
import sys
import urllib.request

REMOTE = ".htaccess"


def parse_creds(path):
    raw = open(path, encoding="utf-8", errors="replace").read()
    u = re.search(r"^\s*user:\s*(\S+)", raw, re.M)
    p = re.search(r"^\s*pass:\s*(\S+)", raw, re.M)
    if not u or not p:
        sys.exit("credential file must contain 'user:<u>' and 'pass:<p>' lines")
    return u.group(1), p.group(1)


def connect(host, user, passwd, port=21):
    f = ftplib.FTP()
    f.connect(host, port, timeout=30)
    f.login(user, passwd)
    f.voidcmd("TYPE I")
    return f


def retr(f, remote):
    buf = []
    f.retrbinary("RETR " + remote, buf.append)
    return b"".join(buf)


def stor(f, remote, data):
    f.storbinary("STOR " + remote, io.BytesIO(data))


def split_lines(data):
    """Split preserving the fact that line endings may already be doubled."""
    return re.split(rb"\r\n|\r|\n", data)


def join_lines(lines):
    # Always emit clean \n. Repeated ASCII uploads leave \r\r\n in these files and
    # a naive split/join reproduces the doubling.
    return b"\n".join(l for l in lines)


def profile(data):
    txt = data.decode("utf-8", "replace")
    ips = re.findall(r"deny from\s+([0-9a-fA-F.:]+(?:/\d+)?)", txt, re.I)
    print("bytes:      ", len(data))
    print("lines:      ", len(split_lines(data)))
    print("doubled CR: ", b"\r\r\n" in data)
    print("deny lines: ", len(ips), "(unique", len(set(ips)), ")")
    print("CIDR forms: ", sum(1 for i in ips if "/" in i))
    if ips:
        print("by /8:", dict(collections.Counter(i.split(".")[0] for i in ips).most_common(15)))
    print("--- non-deny structure ---")
    for line in txt.splitlines():
        s = line.strip()
        if s and not s.lower().startswith("deny from"):
            print("   ", s[:110])


def strip_deny(data, keep):
    """Drop every 'deny from' line except those whose token is in keep."""
    kept, removed, preserved = [], 0, 0
    for line in split_lines(data):
        s = line.strip().lower()
        if s.startswith(b"deny from"):
            m = re.search(rb"deny from\s+(\S+)", s)
            token = (m.group(1).decode() if m else "").strip()
            if token and token in keep:
                preserved += 1
                kept.append(line.rstrip(b"\r"))
                continue
            removed += 1
            continue
        kept.append(line.rstrip(b"\r"))
    return join_lines(kept), removed, preserved


def block(data, ips):
    body = [b"<RequireAll>", b"    Require all granted"]
    for ip in ips:
        body.append(b"    Require not ip " + ip.encode())
    body.append(b"</RequireAll>")
    existing = data.rstrip(b"\r\n")
    return existing + b"\n" + b"\n".join(body) + b"\n"


def probe(urls, ctx):
    bad = []
    for url in urls:
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
            r = urllib.request.urlopen(req, timeout=25, context=ctx)
            code, n = r.getcode(), len(r.read())
        except Exception as e:
            code, n = getattr(e, "code", type(e).__name__), 0
        print("   probe %-46s %s %sB" % (url, code, n))
        if not (isinstance(code, int) and 200 <= code < 400) or n == 0:
            bad.append((url, code))
    return bad


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--host", required=True)
    ap.add_argument("--creds", required=True)
    ap.add_argument("--port", type=int, default=21)
    ap.add_argument("--remote", default=REMOTE)
    ap.add_argument("--purpose", default="preedit")
    ap.add_argument("--probe", action="append", default=[],
                    help="URL to require 2xx/3xx after the write; repeatable")
    ap.add_argument("--insecure", action="store_true", help="skip TLS verification on probes")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("dump")
    sd = sub.add_parser("strip-deny")
    sd.add_argument("--keep", help="file of IP tokens to KEEP blocked, one per line")
    sd.add_argument("--dry-run", action="store_true")
    bl = sub.add_parser("block")
    bl.add_argument("--ips", required=True, help="comma-separated addresses/CIDRs")
    bl.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()

    user, passwd = parse_creds(a.creds)
    print("user:", user[:3] + "***", "| pass len", len(passwd))

    f = connect(a.host, user, passwd, a.port)
    try:
        orig = retr(f, a.remote)
        print("=== current %s ===" % a.remote)
        profile(orig)

        if a.cmd == "dump":
            return 0

        if a.cmd == "strip-deny":
            keep = set()
            if a.keep:
                keep = {l.strip() for l in open(a.keep, encoding="utf-8") if l.strip()}
                print("keeping %d classified entries" % len(keep))
            new, removed, preserved = strip_deny(orig, keep)
            print("removed %d deny lines, preserved %d" % (removed, preserved))
        else:
            ips = [s.strip() for s in a.ips.split(",") if s.strip()]
            new, removed, preserved = block(orig, ips), 0, len(ips)
            print("added %d block rules (Require not ip)" % len(ips))

        if b"deny from" not in orig.lower() and a.cmd == "strip-deny":
            print("nothing to strip")
        if len(new) < 32:
            sys.exit("refusing: transformed file is implausibly small (%d B)" % len(new))
        print("new size: %d B (was %d B)" % (len(new), len(orig)))

        if getattr(a, "dry_run", False):
            print("--- dry run, not uploaded ---")
            print(new.decode("utf-8", "replace"))
            return 0

        stamp = datetime.datetime.now().strftime("%Y%m%d-%H%M%S")
        bak = "%s.bak-%s-%s" % (a.remote, a.purpose, stamp)
        stor(f, bak, orig)
        print("backup ->", bak)

        stor(f, a.remote, new)
        verify = retr(f, a.remote)
        assert verify == new, "read-back does not match what was uploaded"
        print("uploaded and read back %d B" % len(verify))
    finally:
        f.quit()

    if not a.probe:
        print("WARNING: no --probe given; HTTP behaviour unverified")
        return 0

    ctx = ssl.create_default_context()
    if a.insecure:
        ctx.check_hostname = False
        ctx.verify_mode = ssl.CERT_NONE
    print("=== post-change probes ===")
    bad = probe(a.probe, ctx)
    if bad:
        print("PROBE FAILED:", bad, "-- restoring backup")
        f = connect(a.host, user, passwd, a.port)
        try:
            stor(f, a.remote, orig)
            print("restored %d B from memory; backup kept at %s" % (len(orig), bak))
        finally:
            f.quit()
        return 2

    print("OK — write verified and site still serving")
    return 0


if __name__ == "__main__":
    sys.exit(main())
