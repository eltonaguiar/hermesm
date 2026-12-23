# Kilo Gateway

- **Base URL**: `https://api.kilo.ai/api/gateway` (OpenAI-compatible, `/v1`).
- **Model aliases**: `kilo-auto/free` routes to a free hosted model (observed: `nvidia/nemotron-3-ultra-550b-a55b:free`); `kilo-auto` is the paid route; `kilo-auto/small` is blacklisted in the user's kilo config.
- **Auth**: JWT bearer token. Claims include `env=production`, `kiloUserId`, `apiTokenPepper`, `version`, `iat`, `exp`. No auto-refresh — reissue when expired.
- **Route behavior**: free alias returns 200 when the key is good (content can be empty when the model finishes reasoning on some prompts — retry or treat a non-401 response as valid). Paid alias returns 402 `Low Credit Warning` when balance is negative, with `buyCreditsUrl` in the error.
- **Where kilo keys live on this machine**:
  - `diag/providers.json` — the provider catalog. Provider id `kilo` displays as name **"Kilo Gateway"** and is marked `configured: 1`. Users refer to the key by this display name, which differs from both the env var (`KILOCODE_API_KEY`) and the provider id (`kilocode`) — when a user says "the key called kilo gateway", search catalogs by display name before concluding it is absent.
  - `~/.config/kilo/kilo.jsonc` plus `*.bak*` files (backups often hold older real keys, e.g. `sk_...` / `sk-...` formats).
  - Desktop-app AppData: `Roaming/Kilo Desktop/Local Storage/leveldb` and `Cache/Cache_Data` (JWT material).
  - Hermes credential pool: `auth.json` → `credential_pool.kilocode` with source `env:KILOCODE_API_KEY`, base_url = gateway. The `kilo` provider also accepts `KILO_API_KEY`.
- **Repair**: set both `KILOCODE_API_KEY` and `KILO_API_KEY` (user-level `setx`) so both the kilocode pool and the kilo provider resolve the new key.
