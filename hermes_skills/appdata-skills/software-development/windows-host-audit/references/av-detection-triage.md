# Triaging an antivirus detection: is the label or the file the evidence?

Use when an AV product reports malware, cryptojacking, a trojan or a keylogger on this host, and
the question is whether the machine is actually compromised.

## The rule

**A threat label is the vendor's heuristic output, not a statement about the file.** Both false
positives and real detections carry the same alarming name. Decide from the artefact: signature,
content, and whether it ever executed. Never reason about containment from the label alone, and
never reassure or alarm the user from the label alone either.

Say plainly which way the evidence points. "Not suspicious — valid signature from the named
publisher and never executed" is a finding. "Probably fine" is not.

## Three decisive tests, cheapest first

### 1. Signature — the fastest kill shot for a false positive

```powershell
$s = Get-AuthenticodeSignature -LiteralPath $path
$s.Status; $s.SignerCertificate.Subject
(Get-FileHash -LiteralPath $path -Algorithm SHA256).Hash
```

An Authenticode signature is computed over the file's contents. A valid signature whose subject is
the product's real publisher means the bytes are **unmodified** — malicious code cannot be injected
into a signed vendor installer without breaking it. Read `Status`, not just the presence of a
signature: `Valid` clears it, `HashMismatch` is the alarming one, `NotSigned` proves nothing either
way.

Also dump the chain and the timestamp countersignature. Short-lived publisher certificates (a
3-day validity is normal for Microsoft's verified-publisher programme) are fine **if** a timestamp
authority countersigned at signing time — that preserves validity after the certificate expires.
Check expiry against the countersignature date, not against today.

### 2. Content — test the name against the bytes

A detection name encodes what the vendor claims to have found. Test that claim directly.

| name contains | test |
|---|---|
| `ANSI` / script trojan | count `0x1B` ESC bytes and other control bytes |
| `Miner` | look for pool-connection strings and hashing-algorithm constants, then read whether each hit is code or an incidental symbol name |
| `Downloader` | look for `curl`/`powershell`/`invoke`/`base64`/`iex`/`wget` |

```python
d = open(path,'rb').read()
print(d.count(b'\x1b'), sum(1 for b in d if b < 9 or (13 < b < 32)))
```

A file flagged `Trojan.ANSI.*` with **zero** escape bytes and zero control bytes cannot be that
thing. State the count, not an impression.

Two content traps that are not evidence either way: compressed installer payloads (Inno Setup /
LZMA) return nothing from `strings`, so empty output proves nothing — fall back to the signature;
and a hashing-algorithm constant can appear as an innocent **field name** inside a legitimate
installer, so read whether a hit is a symbol rather than whether the token is present.

### 3. Execution — did it run, or was it merely present?

Read the process and role columns of the detection row. A role of `Initiator` means that process
performed the file operation — which is exactly what a browser writing a response body into its
HTTP cache looks like. **A file in a cache is not an executed file.**

Confirm with a live check rather than inference: no process from that path, no scheduled task, no
service, and no listener on the usual callback ports. Absence of all four is the evidence that it
did not run; the log's silence is not.

## Reading the scan log correctly

- **Count by the threat-name column, never by `status = 'Detected'`.** The AV logs its own actions
  as separate rows — `Deleted`, `Backup copy created`, `Corrupted` — and those rows carry the same
  threat name. Counting only `Detected` undercounts the incident and, worse, hides the rows where
  the product **destroyed** something.
- **A `Deleted` row is not recoverable by default.** Verify the quarantine backup actually holds
  the file (size, contents) before telling a user their data can be restored. A product that
  "backs up then deletes" may retain nothing; `ls` the original path and report it gone.
- **Distinguish cloud-only from analysed verdicts.** A `UDS:` prefix with a cloud-protection verdict
  code means a reputation match with no local analysis — the FP-prone category. `HEUR:` and
  `Heuristic analysis` are static heuristics, also FP-prone. Neither is proof either way; they only
  tell you how much scrutiny the verdict received.
- **A mass of `Processing error` rows is usually one process, one directory, one tight time
  window.** Group by process exe, top-level directory, verdict code, and time distribution before
  treating it as incident data. Measured: ~11.5k such rows were 100% one tool reading one cloud-sync
  folder inside 77 seconds — placeholder files it genuinely could not read. That is scan noise, and
  it was the bulk of the log.

## Artefact verdicts worth recognising

- **`.eot` webfont reported `Corrupted` with an `EOT` suffix in the path.** The AV read the font's
  own internal EOT header as an NTFS alternate data stream. Confirm with
  `Get-Item -LiteralPath <f> -Stream *`: only `:$DATA` and `Zone.Identifier` means the stream never
  existed and the finding is an artefact.
- **A vendor-signed installer flagged as a miner.** Check the signer, then check the install state.
  If it is not installed and the only copy is an interrupted partial download, the correct
  recommendation is to delete the partial file — it is non-functional either way.
- **A detection on a text/document file.** `.md`, `.txt`, `.json` flagged as a script trojan is
  almost always a heuristic misfire on character encoding. Run test 2 and report the byte counts.

## Reporting

Lead with the verdict, then the evidence per detection in a small table (file, verdict, decisive
test, result). Then: what was actually destroyed, what remains unrecoverable, and the residual
surface that was **not** examined — then the changelog path.

Two integrity obligations that this user will check:

- If an earlier statement in the same session accepted the label at face value, **retract it
explicitly** and say which test overturned it. Do not quietly change the conclusion.
- A clean verdict covers only what was tested. State the untested edges (other user profiles,
  manual-start services, non-Chrome browsers, unscanned files, firmware) as gaps, not as clean.
