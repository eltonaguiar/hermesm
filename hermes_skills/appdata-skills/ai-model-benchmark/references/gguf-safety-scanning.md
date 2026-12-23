# GGUF safety / backdoor scanning

Auditing model files for hidden malware, appended payloads, and poisoned chat
templates WITHOUT running the model. Use this when asked to "double-check every
.gguf is safe" or to confirm a downloaded model has no backdoor.

## Layered checks

1. **Magic-byte gate (fast, format only)** — first 16 bytes of every candidate:
   magic must be `GGUF`; version u32 at offset 4; tensor count u64 at offset 8
   (hundreds–thousands for a real model; a sharded continuation file legitimately
   shows few). Non-GGUF files (empty 0-byte ghosts, `MZ`/`\x7fELF` executables,
   recycle-bin `$I*` MFT metadata named `*.gguf`) are junk, not models.
2. **Deep scan (gguf-radar, offline static)** — detects appended binary payloads
   after the last tensor, YARA rules, and poisoned chat templates vs base models.
   This is the step a magic check cannot do.

## Install

Use the PyPI wheel — the `git+https://…` URL form silently produces empty output
and leaves the `gguf-radar` binary missing:

```bash
python -m pip install gguf-radar
```

## Scan

```bash
# local file(s) or folder(s) — folder targets scan every GGUF inside
python -m gguf_radar scan <path-to-file-or-folder> ... --no-color --json <abs-report-path>
```

- Pass `--json <absolute path>` — a relative path lands under the CURRENT working
  directory (a nested `scratch/scratch/x.json` happens when cwd is already scratch).
- The report file holds `targets_scanned`, `results[]` (per file: verdict), and a
  summary line: `MALICIOUS=0 SUSPICIOUS=0 CLEAN=N ERROR=0`.
- Summary verdicts: `[CLEAN]`, `[MALICIOUS]`, `[SUSPICIOUS]`, `[ERROR]`.
- `sanitize` subcommand rebuilds a clean copy stripping flagged payloads/templates:
  `python -m gguf_radar sanitize suspicious.gguf -o clean.gguf`.
- `compare-template` diffs a file's chat template against the base model's.

## Reading verdicts — what is NOT a finding

- `Note: N zero-scale block(s) hold unused bytes` — normal quantizer output
  (imatrix/GSQ packs), does not affect the verdict.
- `Note: N block(s) with an ordinary scale hold data in bits that no weight
  depends on` — same, normal; `sanitize` clears them if byte-perfect files are
  wanted.
- Chat-template `[INFO] conditional_logic_bomb … 0/100` — an INFO note (e.g. a
  literal `"2"` conditional in a stock template), NOT a verdict change; only
  non-zero risk / MALICIOUS/SUSPICIOUS rows matter.
- `CLEAN` with notes = safe to use. Only `MALICIOUS`/`SUSPICIOUS` (or an ERROR)
  blocks deployment.

## Verifying remote / second-host copies without hashing terabytes

Full `sha256sum` of multi-hundred-GB packs times out. To confirm a remote copy is
byte-identical to a locally-scanned-clean file, hash a window at each end:

```python
import hashlib, os
def partial(path, window=8*1024*1024):
    size = os.path.getsize(path)
    h = hashlib.sha256()
    with open(path, "rb") as f:
        h.update(f.read(window))          # head
        f.seek(max(0, size - window))
        h.update(f.read(window))          # tail
    return h.hexdigest()[:12], size
```

Run the same function on both hosts and require equal (head, tail) prefixes AND
equal file sizes. Identical windows on 100+GB files is overwhelming evidence of a
byte-identical copy for a scan you already trust; full hashing is unnecessary.

## Rules

- Never run the model or execute its template to "test" it — the whole point is
  offline static analysis; running an untrusted template is the attack.
- Scan AFTER download completes and BEFORE launch (a launch mid-copy fails with
  `cannot open` on a half-written shard anyway).
- The scan's `--json` report is the artifact to keep with the bench results, not
  the raw terminal colors.
