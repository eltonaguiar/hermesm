# Backup coverage: measure it, don't trust the archive step

A backup job that only checks "did we produce at least one file" reports green while individual dumps are
empty or partial. Everything below is read-only and cheap; run it before telling anyone a database is
backed up.

## 1. Size and table count on each host

`information_schema` works over `mysql.connector` on both hosts (GoDaddy needs the client IP whitelisted —
use the gx10 runner, not a GitHub-hosted one).

```python
import mysql.connector
for db in ["deals", "events", "favcreators", "memecoin", "news", "sportsbet", "stocks", "tvmoviestrailers"]:
    name = "ejaguiar1_" + db
    cx = mysql.connector.connect(host="mysql.50webs.com", user=name,
                                  password=f"{db}1234560", database=name, connection_timeout=25)
    cur = cx.cursor()
    cur.execute("""SELECT COUNT(*), IFNULL(ROUND(SUM(data_length+index_length)/1048576,1),0)
                   FROM information_schema.tables WHERE table_schema=%s""", (name,))
    print(name, cur.fetchone())
    cur.execute("""SELECT table_name, ROUND((data_length+index_length)/1048576,1) mb, table_rows
                   FROM information_schema.tables WHERE table_schema=%s
                   ORDER BY (data_length+index_length) DESC LIMIT 8""", (name,))
    for row in cur.fetchall():
        print("   ", row)
    cx.close()
```

Run it against the dumping host and the source host. A database whose two copies differ by orders of
magnitude means one of them is a pruned mirror; name which side you are backing up.

## 2. Pull the artifact and decompress every file

```bash
gh run download <run_id> --repo <owner>/<repo> -n db-backup-<YYYY-MM-DD> -D /tmp/bk
```

```python
import glob, gzip, os, re
for f in sorted(glob.glob("/tmp/bk/*.sql.gz")):
    plain = gzip.open(f, "rb").read()
    tables = re.findall(rb"CREATE TABLE `([^`]+)`", plain)
    print(f"{os.path.basename(f):38s} {os.path.getsize(f):>10} gz {len(plain):>11} plain "
          f"{len(tables):4d} tables {[t.decode() for t in tables[:3]]}")
```

A file of a few hundred bytes is a header with no `CREATE TABLE` — an empty database, or a failed dump.
Decide which by comparing with step 1: a source with 0 tables makes an empty dump correct.

## 3. Diff the table sets

```python
missing = [t for t in source_tables if t not in backup_tables]
```

Report the count and a sample, per database. Partial coverage is the normal finding, not an exception —
one measured run shipped 300 of 477 stocks tables and 58 of 59 favcreators tables.

## 4. What the numbers decide

- Small databases (~60 MB compressed/day) fit an artifact chain comfortably.
- A multi-gigabyte database does not: one artifact is capped at 10 GB, artifacts share the plan storage
  quota, and they expire. Exclude the giant tables explicitly, or move them to object storage.
- Every claim should carry the number it rests on: "stocks: 300/477 tables, 32 MB of 57 GB" is a backup
  report; "backup succeeded" is not.
