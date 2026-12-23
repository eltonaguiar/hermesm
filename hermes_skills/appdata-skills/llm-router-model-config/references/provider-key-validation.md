# Validating a Hermes provider key (locate + probe)

Use when a provider route fails auth (401 / `INVALID_TOKEN` / `authentication_required`)
and you must confirm whether the key itself is bad, not the config.

## 1. Find which credential the provider actually uses

- `C:/Users/zerou/AppData/Local/hermes/auth.json` → `credential_pool.<provider>[0]`
  gives `source` (an env var, e.g. `env:KILOCODE_API_KEY`), `base_url` and `auth_type`.
  Do not read/copy the secret value; read the SOURCE name only.
- The env var is usually NOT exported into your shell (searching the shell environment for it
  returns empty).
  Its value lives in Hermes' terminal snap files:
  `C:/Users/zerou/AppData/Local/hermes/cache/terminal/hermes-snap-*.sh` (`declare -x <ENVVAR>="..."`).
  Enumerate ALL distinct values across snaps (older snaps can carry a different/older key).
- The running provider's base_url comes from the same auth.json entry (e.g.
  `https://api.kilo.ai/api/gateway`).

## 2. Probe with a REAL inference call, never the models list

- `GET /models` or `GET /v1/models` is often served UNAUTHENTICATED: it returns 200 even
  with a revoked/expired key, so a 200 there proves nothing.
- The decisive test is the provider's actual chat endpoint:
  `POST {base_url}/v1/chat/completions` with a minimal payload. 200 = key valid;
  401 `INVALID_TOKEN` = key dead (observed on Kilo: /models 200, chat 401).
- Capture the response body's error code/type verbatim for the report.

## 3. Cross-reference a keys-ledger CSV when the user points at one

- The ledger is `C:/Users/zerou/Desktop/viablekeys.csv` (columns: platform|key|label|base_url).
- A missing row for the provider IS a finding: no spare key for it lives in the ledger.
- Candidate keys of the same shape under OTHER vendor labels (e.g. JWT `eyJ…` values for
  clod/logfare/moondream/puter) belong to those providers — test each candidate against the
  TARGET provider and keep only a live 200; do not assume any ledger candidate works.

## 4. Report

- State the verdict with the exact HTTP status + error code (e.g. chat POST → 401 INVALID_TOKEN).
- A dead key is fixed by re-signing-in at the provider (mint a fresh token), NOT by an
  edit to config.yaml — a config edit cannot repair a revoked credential.
- Never print the key value; report length/prefix/suffix only when useful.
