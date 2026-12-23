# -*- coding: utf-8 -*-
"""Audit one directory under a shared-hosting FTP root.

Read-only. Walks the tree, inventories risky file classes, reads every .htaccess,
and content-scans a targeted subset of PHP for dangerous sinks and kit markers.
Writes one JSON per audited entry to OUTDIR.

    python3 audit_vhosts.py --list                    # enumerate the FTP root
    python3 audit_vhosts.py findtorontoevents.ca ...  # audit one or more entries

Credentials: reads the password from the host's own secrets file by label and
never prints it. Adjust HOST/USER/SECRETS for the account you are on.
Before auditing a whole account, resolve the pitfalls in SKILL.md:
  * 412 from the WAF is not proof of a block
  * a directory that 500s on a nonexistent path is broken, not leaking
  * a soft-404 directory makes 404 meaningless; only 403 counts
  * files at the FTP root are usually outside every docroot
"""
import ftplib
import hashlib
import io
import json
import os
import re
import sys
import time

HOST = "ftps2.50webs.com"
USER = "ejaguiar1"
SECRETS = os.path.expanduser("~/dbpasses.txt")
LABEL = "50WEBS_FTP"
OUTDIR = "/tmp/vhost_audit"

SKIP_DIRS = {"node_modules", ".git", "vendor", "bower_components", "_next",
             "cache", "tmp"}

RISKY_EXT = [".env", ".sql", ".sql.gz", ".dump", ".tgz", ".tar.gz", ".7z",
             ".bak", ".old", ".orig", ".swp", ".swo", ".htpasswd", ".htacl",
             ".htgroup", ".my.cnf", ".netrc", ".zip", ".rar", ".bz2", ".gz"]

KIT_MARKERS = ["oldyhub", "ALLOWED_HOSTNAME", "RECAPTCHA_ACTION", "VISIT_LOG_FILE",
               "easybank", "appeasy", "easyapp", "firstlevel", "de-de"]

DANGEROUS = [
    (r"\beval\s*\(", "eval"),
    (r"\bassert\s*\(", "assert"),
    (r"\bbase64_decode\s*\(", "base64_decode"),
    (r"\bgzinflate\s*\(", "gzinflate"),
    (r"\bstr_rot13\s*\(", "str_rot13"),
    (r"\bshell_exec\s*\(", "shell_exec"),
    (r"\bpassthru\s*\(", "passthru"),
    (r"\bproc_open\s*\(", "proc_open"),
    (r"\bpopen\s*\(", "popen"),
    (r"\bsystem\s*\(", "system"),
    (r"\bexec\s*\(", "exec"),
    (r"move_uploaded_file\s*\(", "move_uploaded_file"),
    (r"\$_FILES\s*\[", "_FILES"),
    (r"\$_POST\s*\[", "_POST"),
    (r"\$_GET\s*\[", "_GET"),
    (r"\$_REQUEST\s*\[", "_REQUEST"),
    (r"header\s*\(\s*[\"']Location:\s*https?://", "ext_redirect"),
    (r"\bDROP\s+DATABASE\b", "drop_database"),
]
DANGER_RE = [(re.compile(p, re.I), n) for p, n in DANGEROUS]

SCAN_NAME_HINTS = ("upload", "debug", "test", "export", "admin", "shell")
SCAN_PATH_HINTS = ("/thumbnails/", "/uploads/", "/attachments/", "/api/")


def read_password():
    lines = open(SECRETS, encoding="utf-8", errors="replace").read().splitlines()
    for i, line in enumerate(lines):
        if line.strip().startswith(LABEL):
            for j in range(i + 1, min(i + 4, len(lines))):
                if lines[j].strip():
                    return lines[j].strip()
    raise SystemExit("credential label %r not found in %s" % (LABEL, SECRETS))


def connect(pw, tries=4):
    last = None
    for attempt in range(tries):
        try:
            f = ftplib.FTP()
            f.connect(HOST, 21, timeout=90)
            f.login(USER, pw)
            f.voidcmd("TYPE I")
            f.set_pasv(True)
            return f
        except Exception as exc:            # noqa: BLE001 - retry any connect fault
            last = exc
            time.sleep(2 + attempt * 2)
    raise SystemExit("FTP connect failed after %d tries: %s" % (tries, last))


def retr(f, path, pw, cap=3_000_000):
    """Download with the PASV-desync retry these servers are known to cause."""
    for _ in range(3):
        try:
            buf = io.BytesIO()
            f.retrbinary("RETR " + path, buf.write)
            data = buf.getvalue()
            return data if len(data) <= cap else data[:cap]
        except ftplib.error_reply as exc:
            if "TYPE is now 8-bit binary" not in str(exc):
                raise
            try:
                f.voidcmd("TYPE I")
            except Exception:               # noqa: BLE001 - reconnect on any fault
                f = connect(pw)
            time.sleep(1)
        except Exception:                   # noqa: BLE001 - unreadable file is data
            return None
    return None


def walk(f, root, max_depth=12):
    """Return [(path, size, is_dir)]; skips heavy dirs but records they exist."""
    out = []
    stack = [(root, 0)]
    while stack:
        cur, depth = stack.pop()
        if depth > max_depth:
            continue
        try:
            f.cwd(cur)
            names = []
            f.retrlines("LIST -a", names.append)
        except Exception:                   # noqa: BLE001 - a 550 here is a finding
            continue
        for entry in names:
            parts = entry.split(None, 8)
            if len(parts) < 9:
                continue
            perm, name = parts[0], parts[8]
            if name in (".", ".."):
                continue
            try:
                size = int(parts[4])
            except (ValueError, IndexError):
                size = None
            path = cur.rstrip("/") + "/" + name
            is_dir = perm.startswith("d")
            out.append((path, None if is_dir else size, is_dir))
            if is_dir and name.lower() not in SKIP_DIRS:
                stack.append((path, depth + 1))
    return out


def audit(entry, pw):
    root = entry if entry.startswith("/") else "/" + entry
    print("[%s] walking %s" % (time.strftime("%H:%M:%S"), root), flush=True)
    f = connect(pw)
    entries = walk(f, root)
    files = [(p, s) for p, s, d in entries if not d]
    dirs = [p for p, s, d in entries if d]
    print("[%s]   %d dirs, %d files" % (time.strftime("%H:%M:%S"), len(dirs), len(files)),
          flush=True)

    low = lambda p: p.lower()                 # noqa: E731 - local shorthand
    risky = [{"path": p, "size": s, "ext": [e for e in RISKY_EXT if low(p).endswith(e)]}
             for p, s in files if any(low(p).endswith(e) for e in RISKY_EXT)]

    htaccess = []
    for p, _s, is_dir in entries:
        if is_dir or not os.path.basename(p).lower().startswith(".htaccess"):
            continue
        data = retr(f, p, pw, cap=200_000)
        if data is None:
            htaccess.append({"path": p, "error": "unreadable"})
            continue
        txt = data.decode("utf-8", "replace")
        htaccess.append({
            "path": p,
            "size": len(data),
            "has_Options_Indexes": "options -indexes" in txt.lower(),
            "has_env_block": bool(re.search(r"[.]env", txt, re.I)),
            "has_git_block": bool(re.search(r"[.]git", txt, re.I)),
            "has_sql_block": bool(re.search(r"[.]sql", txt, re.I)),
            "deny_lines": len(re.findall(r"(?im)^\s*deny from\b", txt)),
            "rewrite_f_count": len(re.findall(r"\[F,L\]", txt, re.I)),
            "secruleengine_off": "secruleengine off" in txt.lower(),
            "sha256": hashlib.sha256(data).hexdigest(),
        })

    targets = [
        (p, s) for p, s in files
        if low(p).endswith((".php", ".phtml", ".phar"))
        and (os.path.basename(low(p)).startswith("_")                                  # noqa: E129
             or any(h in os.path.basename(low(p)) for h in SCAN_NAME_HINTS)
             or any(h in low(p) for h in SCAN_PATH_HINTS))
    ]
    print("[%s]   content-scanning %d php" % (time.strftime("%H:%M:%S"), len(targets)),
          flush=True)

    flagged, kit, scanned = [], [], 0
    for p, s in targets:
        if s is not None and s > 2_000_000:
            continue
        if scanned and scanned % 40 == 0:
            try:
                f.voidcmd("NOOP")
            except Exception:               # noqa: BLE001 - reconnect on any fault
                f = connect(pw)
        data = retr(f, p, pw, cap=500_000)
        if data is None:
            continue
        scanned += 1
        txt = data.decode("utf-8", "replace")
        sinks = sorted({name for rx, name in DANGER_RE if rx.search(txt)})
        body = txt.lower()
        for marker in KIT_MARKERS:
            if marker.lower() in body:
                kit.append({"path": p, "marker": marker})
        if sinks:
            flagged.append({"path": p, "sinks": sinks, "size": len(data)})

    result = {
        "entry": entry, "root": root,
        "scanned_at_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "n_dirs": len(dirs), "n_files": len(files),
        "n_php": sum(1 for p, _ in files if low(p).endswith(".php")),
        "n_php_scanned": scanned,
        "n_risky": len(risky), "risky_files": risky[:400],
        "htaccess": htaccess,
        "n_php_flagged": len(flagged), "php_flagged": flagged[:200],
        "n_kit": len(kit), "kit_markers": kit[:100],
    }
    os.makedirs(OUTDIR, exist_ok=True)
    safe = entry.strip("/").replace("/", "_") or "ROOT"
    with open(os.path.join(OUTDIR, safe + ".json"), "w", encoding="utf-8") as fh:
        json.dump(result, fh, indent=1)

    print("[%s]   RESULT %s: files=%d php=%d risky=%d phpFlagged=%d kit=%d htaccess=%d"
          % (time.strftime("%H:%M:%S"), entry, len(files), result["n_php"],
             len(risky), len(flagged), len(kit), len(htaccess)), flush=True)
    try:
        f.quit()
    except Exception:                       # noqa: BLE001 - best effort close
        pass
    return result


def main(argv):
    pw = read_password()
    if not argv or argv[0] == "--list":
        f = connect(pw)
        f.retrlines("LIST -a", lambda line: print(line))
        try:
            f.quit()
        except Exception:                   # noqa: BLE001 - best effort close
            pass
        return 0
    for entry in argv:
        try:
            audit(entry, pw)
        except Exception as exc:            # noqa: BLE001 - keep going per entry
            print("[!] %s FAILED: %s" % (entry, exc), flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
