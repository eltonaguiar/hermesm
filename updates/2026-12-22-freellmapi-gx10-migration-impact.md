FREELLMAPI -> GX10 TRANSITION: FULL IMPACT INVENTORY
agent / model / chat / session: hermes / deepseek-v4.1-flash / whatsapp DM with Elton / 20261210_162320_9b357b0e
measured: 2026-12-22 (all probes below were run live in this session, not recalled)

WHY THIS NOTE EXISTS
Elton plans to move the FreeLLMAPI router off this Windows box onto gx10 (192.168.2.52). This is the inventory of
every client that hardcodes the router's address, and every client that has a model list baked into its config.
The short version: the router is the PRIMARY brain for Hermes, and 9 separate config surfaces point at
127.0.0.1:31415. A naive move breaks all of them at once.

CURRENT ROUTER STATE (verified this session)
- Process: FreeLLMAPI 0.4.1, Windows, PID on 0.0.0.0:31415 (not 127.0.0.1-only).
- GET /livez -> {"status":"ok","version":"0.4.1","stored_keys_decryptable":true}
- LAN bind answers from off-box: http://192.168.2.32:31415/livez -> 200. So LAN clients can already be cut over
  to the Windows box's LAN IP today, as a rehearsal.
- State that MUST move with it: %APPDATA%\FreeLLMAPI\freeapi.db (providers, models, profiles, cooldown and
  quota tables) AND the neighbouring .encryption-key file. Provider keys are AES-GCM encrypted with that file;
  copying the DB without it means every stored key is undecryptable and every provider 401s. /livez reports
  "stored_keys_decryptable" precisely so a migration can be verified in one call.

CLIENTS THAT HARDCODE 127.0.0.1:31415  (change = host swap, one line each)

1. Hermes itself - the big one, this is not a fallback, it is the default model.
   config.yaml providers.freellmapi: api + base_url = http://127.0.0.1:31415/v1
   model.default = auto:reliable with model.provider = custom:freellmapi
   providers.freellmapi.models: 10 pinned ids (qwen3.8-27b, DeepSeek-V4-Flash, DeepSeek-V4.1-Flash, gpt-6-luna,
     qwen3.8-flash, gemma-4-31b-it, DeepSeek-V4.1-Flash-1017, nemotron-3-ultra-550b-a55b,
     nemotron-3.5-lightning-30b-a3b, nemotron-3-nano-omni-30b-a3b-reasoning)
   delegation.backends.model_map.options: 14 total, 13 route through custom:freellmapi (fr-auto, pool-nvidia,
     fr-luna, fr-mm, pool-agnes, fr-fast, fr-q37, pool-apertis, fast, fr-more, fr-ds1017, fr-chaiku, fr-qw4);
     only KILO escapes to kilocode.
   auxiliary.compression: provider custom:freellmapi, base_url http://127.0.0.1:31415/v1, model auto:reliable
   fallback_providers[0]: {provider: custom:freellmapi, model: auto:reliable}
   => after the move, if the URL is stale, Hermes loses its main model, its compression, its fallback #1 and
      13 of 14 delegation routes in one edit-free failure.

2. opencode  (~/.config/opencode/opencode.json)
   provider.freellmapi.options.baseURL = http://127.0.0.1:31415/v1
   default model = freellmapi/auto ; 17 hardcoded model ids
   (auto, auto:fast, auto:more, auto:reliable, auto:giant context, fusion, deepseek-v4.1-flash-1017,
    deepseek-v4-flash, qwen3.8-flash, agnes-3.0-flash, minimax-m3.1-flash, gpt-6-luna, qwen3.7-flash,
    claude-haiku-5.5, nemotron-3.5-lightning, nemotron-3-ultra-550b-a55b, nemotron-3-nano-omni-30b-a3b-reasoning)

3. kilo  (~/.config/kilo/kilo.json)
   same baseURL, default model freellmapi/auto, 15 hardcoded ids (the opencode 17 minus two nemotron entries)

4. pi / oh-my-pi  (~/.pi/agent/models.json) - LARGEST hardcoded list on the machine
   providers.freellmapi.baseUrl = http://127.0.0.1:31415/v1 , api openai-completions, 1,112 model entries
   ~/.pi/agent/settings.json: defaultProvider freellmapi, defaultModel auto
   => 1,112 rows of catalogue data frozen into a client config. This is the single worst offender for drift, and
      it will silently keep offering ids the moved router may no longer route.

5. openmausbot  (~/.openmausbot/config.json)
   openaiCompat.url = http://127.0.0.1:31415  (note: NO /v1 suffix - verify the client appends it before the move,
   otherwise it will look like an auth/host error after cutover)

6. OpenHands  (~/.openhands/profiles/, 6 files)
   freellmapi-auto.json, -auto-reliable.json, -auto-giant.json, -deepseek-v41.json, -kimi-k3.json, -qwen38-flash.json
   each sets base http://127.0.0.1:31415/v1 and model openai/<id> (auto, auto, auto:giant context,
   deepseek-v4.1-flash, kimi-k3, qwen3.8-flash)

7. WSL seat a0 (a0lite)  (~/.a0lite/config/.a0lite/config.json)
   provider freellmapi -> http://172.27.192.1:31415/v1 , model auto:reliable
   This is the ONLY client already using a non-loopback address: 172.27.192.1 is the WSL->Windows host gateway.
   After the move it becomes the gx10 LAN IP. Worth copying this pattern as the migration template.

8. WSL seat mini (mini-swe-agent)  (~/.config/mini-swe-agent/.env)
   OPENAI_API_BASE + OPENAI_BASE_URL = http://127.0.0.1:31415/v1 , MSWEA_MODEL_NAME = openai/auto
   FRAGILE TODAY: inside WSL, 127.0.0.1 is the WSL VM, not Windows. It only works if WSL mirrored networking is
   on (or a relay exists). Any migration testing from this seat will report false failures until this is fixed.

9. Scripts and shell entry points
   skills/autonomous-ai-agents/freellmapi/scripts/ask.py  -> http://%s:31415/v1 with 127.0.0.1 then LAN fallback,
     MODEL map pinned {"freellm": "auto:fast", "g4f": "auto"}
   skills/.../freellmapi/scripts/refresh_routes.py       -> BASE = "http://127.0.0.1:31415"
   ~/bin/askfreellmapi (+ .bak)                           -> calls ask.py --provider freellm
   ~/AppData/Roaming/npm/freellmapi{,.cmd,.ps1}           -> npm shim, resolves the same CLI

SKILLS THAT DOCUMENT THE ROUTER (doc rot risk, not runtime breakage)
Counts of skills whose text references freellmapi or :31415, per skills root:
   C:\Users\zerou\AppData\Local\hermes\skills ......................... 13
   C:\Users\zerou\.agents\skills ..................................... 18
   ...\hermes\profiles\financial-prediction\skills ................... 9
   (plus the hermesm backup copy, which should stay frozen as the pre-move snapshot)
Overlapping names across those roots: 108. The router-critical ones are: freellmapi (3 roots), askfreellmapi
(3 roots), freellmapi-model-targeting, llm-router-model-config, model-probe, model-warm-pool,
hermes-model-fallback-repair, parallel-dispatch, parallel-model-swarm, provider-capacity, ai-model-benchmark,
antigravity-models, agy-swarm, ask4ais, askpollinationsandothers, opencode, omp, searxng-gx10,
subagent-orchestration, scheduled-script-deploy-integrity, windows-native-path-mangling.
Skills that pin model ids in their text (a subset that must be re-verified against the moved catalogue):
   hermes/autonomous-ai-agents/freellmapi SKILL.md -> 11 pinned ids ; .agents copy -> 4 ; provider-capacity -> 1 ;
   omp -> 1 ; software-development -> 1.
Doc updates needed post-move: the "Windows process / desktop launcher / black window / VS Code port shadow"
sections stop applying (no GUI on gx10), and the desktop-session dashboard auth path (/api/auth/desktop-session,
loopback-gated) will no longer be reachable from Windows - UI-mediated repairs (POST /api/keys/custom,
PATCH /api/models/<id>) must be done from gx10 over SSH or via a tunnel.

CRON JOBS REFERENCING THE ROUTER (currently inert)
cron/jobs.json: 3 of 133 jobs mention freellmapi/31415 - strategy-explorer, router-cooldown-hygiene,
oneaiapikey-wiring-reminder. All three are enabled:false today, so the move breaks no scheduled work.

THE MODEL-LIST PROBLEM (separate from the URL problem)
Every client carries its own frozen list: pi 1,112 ids, opencode 17, kilo 15, Hermes 10 + 13 delegation options,
OpenHands 6 profiles with 1 id each, mini 1. None of them query GET /v1/models at runtime. Consequences:
 - after the move, clients advertise ids the router may no longer route (the catalogue in freeapi.db is the truth)
 - a model retired on the router stays selectable everywhere until each file is hand-edited
 - the same drift already causes "invalid model name" style failures today
Recommended shape: keep clients on profile aliases (auto, auto:fast, auto:reliable, auto:giant context, fusion),
which survive catalogue churn; regenerate the per-client lists from GET /v1/models?execution_status=ready after
the move rather than hand-maintaining them.

MIGRATION CHECKLIST DERIVED FROM THE ABOVE
 1. Copy freeapi.db AND .encryption-key to gx10; verify /livez stored_keys_decryptable = true there.
 2. Confirm gx10 :31415 is free (mosquitto :1883 and litellm :4000/:4001 already live on that host).
 3. Swap the host in the 9 surfaces above (5 live apps + 6 OpenHands profiles + 3 scripts).
 4. Fix mini's 127.0.0.1 before trusting any WSL test result; a0's gateway-IP pattern is the correct model.
 5. Re-verify each client with one real completion and read the response model field - request strings are not
    provenance, and this router substitutes silently.
 6. Only then stop the Windows instance; keep it installed for a rollback window.
 7. Re-publish this inventory with post-move measurements and update the 40 skills that document the old host.

WHAT I DID NOT DO
No config was changed. This is measurement only - Elton has not scheduled the cutover. Every number above came
from reading the live files and probing the running router today.
