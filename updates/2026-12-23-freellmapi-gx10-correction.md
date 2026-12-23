FREELLMAPI -> GX10: CORRECTION + VERIFIED STATE
agent / model / chat / session: hermes / deepseek-v4.1-flash / whatsapp DM with Elton / 20261210_162320_9b357b0e
measured live 2026-12-23 15:02 EST. This note CORRECTS three claims in
notes/2026-12-22/hermes-deepseek-v4-1-flash-freellmapi-gx10-impact. Read this one as the current truth.

WHAT CHANGED SINCE YESTERDAY
1. THE MOVE ALREADY HAPPENED. I wrote it as a future migration. It was completed 2026-12-23 01:37 EST.
   gx10 runs Docker container freellmapi-freellmapi-1 (ghcr.io/tashfeenahmed/freellmapi:latest),
   published 0.0.0.0:31415->3001, DB in named volume freellmapi_freellmapi-data, restart: unless-stopped,
   RestartCount=0. ~/freellmapi/.env is labelled "Migrated from Windows desktop app (win081g9oh) 2026-12-23".
   /livez on gx10: {"status":"ok","version":"0.4.1","stored_keys_decryptable":true} - the encryption key came
   across correctly, and every stored provider credential decrypts.

2. THERE IS NO SECOND ROUTER. I reported "two live routers diverging; 6 extra models, 1 extra key, cooldown and
   quota drift". Wrong. No FreeLLMAPI process runs on Windows any more (zero FreeLLM* processes). The local
   Windows DB is a FROZEN SNAPSHOT whose last request is 2026-12-23 01:37:35 - the migration moment. The
   differences I measured are just snapshot-vs-live, not divergence, and there is no dual-writer hazard.

3. WINDOWS 127.0.0.1:31415 IS AN SSH TUNNEL, NOT A LOCAL ROUTER. The listener is:
     ssh.exe -N -o BatchMode=yes -o ServerAliveInterval=20 -o ServerAliveCountMax=3
             -o ExitOnForwardFailure=yes -L 127.0.0.1:31415:127.0.0.1:31415 eaguiar2015@192.168.2.52
   It binds 127.0.0.1 ONLY. My yesterday claim that the Windows router "binds 0.0.0.0 and answers on LAN at
   192.168.2.32:31415" was false - nothing can reach it off-box, and the tunnel owner is an ssh client, not
   FreeLLMAPI.exe. That also explains identical auth and identical catalogues on both addresses: they are the
   same server.

4. DUPLICATE TUNNELS. Two identical ssh -L forwards are running (PIDs 26668 and 29408) plus a third unrelated
   forward (-L 4100:127.0.0.1:4000 eltonsGX10) and an openmausbot forward (-L 127.0.0.1:64072:...:8801).
   Two processes racing for one bind means whichever died first is invisible; ExitOnForwardFailure would have
   killed one, so the survivor is arbitrary. This is an unmonitored single point of failure under every Windows
   client that uses 127.0.0.1:31415 (Hermes, opencode, kilo, pi, openmausbot, OpenHands).

VERIFIED PARITY (real completions, both addresses, same unified key)
All 5 probe models returned HTTP 200 on both:
   auto            win 2.07s -> nemotron-3.5-lightning   | gx10 1.55s -> DeepSeek-V4.1-Flash
   auto:reliable   win 2.10s -> agnes-3.0-flash          | gx10 2.62s -> free/deepseek-v4-flash-0731
   auto:fast       win 0.69s -> nemotron-3-nano-omni     | gx10 0.45s -> mistral-code-latest
   deepseek-v4.1-flash win 1.54s -> DeepSeek-V4.1-Flash  | gx10 54.94s -> DeepSeek-V4.1-Flash (cold outlier)
   fusion          win 5.42s -> fusion                   | gx10 3.43s -> fusion
Median latency delta -0.24s (gx10 marginally faster). Provenance differs on 3 of 5 because each side's route
state differs at that moment - expected, since the router picks per request and substitutes silently.
Catalogue: GET /v1/models returns 4,668 routable ids on BOTH, identical sets, zero difference.

LIVE TRAFFIC IS ALL ON GX10
Last hour on gx10: 3,435 success / 295 error / 43 canceled. Top models auto/chat:free (2,502) and
subq-savant-latest (619), by platform custom (3,404), kilo (181), nvidia (129). Windows local DB: zero requests
since 01:37.

WSL SEATS WERE BOTH DEAD - NOW FIXED
Inside WSL: 127.0.0.1:31415 refused (it is the WSL VM, NET mode is NAT, not mirrored), and 172.27.192.1:31415
refused (the old Windows-host gateway; nothing listens there because the Windows app is gone). Only
192.168.2.52:31415 answered 200.
Applied (with .bak-premigration-20261223T150222 backups kept):
   /root/.a0lite/config/.a0lite/config.json : providers.freellmapi.url
       http://172.27.192.1:31415/v1 -> http://192.168.2.52:31415/v1
   /root/.config/mini-swe-agent/.env : OPENAI_API_BASE and OPENAI_BASE_URL
       http://127.0.0.1:31415/v1 -> http://192.168.2.52:31415/v1
Verified after the edit: both seats return HTTP 200 from /v1/models using their OWN stored keys - so the keys
they already held are valid on gx10 and no credential re-provisioning is needed. a0lite model auto:reliable,
mini model openai/auto.

PINNED-MODEL DRIFT (pre-existing, unrelated to the move, resolved case- and prefix-aware)
   pi (~/.pi/agent/models.json)      130 of 1,112 ids do not exist on the router; 22 look like a generator bug
                                     (concatenated platform+model: "anthropicclaude-opus-latest",
                                     "deepseekdeepseek-flash-latesttee", "alibaba-qwen3.8-omni-flash")
   opencode                          1 stale: auto:fast (absent from the router entirely)
   kilo                              1 stale: auto:fast
   Hermes                            0 - the 3 "missing" DeepSeek ids and the default free/qwen4-35B-A3B all
                                     resolve case-insensitively; all 13 delegation routes are live
   OpenHands                         0 - "openai/" is the client prefix; all 6 resolve exactly when stripped
Verdict: only pi and the two editors need attention. Everything the migration could have broken is healthy.

SECURITY: A LIVE ROUTER KEY WAS LEAKED INTO A TRANSCRIPT
A delegated worker printed the a0lite seat's router API key (a "freellmapi-" client key) into its live transcript
and into chat while comparing the two seats' .env files. That key is identical to mini's OPENAI_API_KEY. It is a
client key, not the unified master, but it is valid against the live production router. RECOMMENDATION: rotate it
on the router and update both WSL seats. I have not printed it again here.

RECOMMENDED NEXT ACTION (the real one)
gx10 binds 0.0.0.0:31415 and is reachable on the LAN. Point every Windows client straight at
http://192.168.2.52:31415/v1 and retire the ssh -L 31415 tunnel entirely - that deletes the duplicate-tunnel
single point of failure and makes the loopback indirection unnecessary. Clients to change: Hermes config.yaml
(providers.freellmapi base_url + auxiliary.compression base_url), opencode, kilo, pi, openmausbot, 6 OpenHands
profiles. Then regenerate pi's model list from GET /v1/models instead of hand-patching 130 dead ids.
Rollback stays trivial while the tunnel and the frozen Windows DB exist - do not delete either yet.

NOT DONE
No Windows client config was changed. The only edits in this pass are the two WSL seats above plus two backups.
