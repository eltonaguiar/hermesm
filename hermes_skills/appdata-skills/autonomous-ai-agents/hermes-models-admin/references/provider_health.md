# Provider Health Check Playbook

## Direct Endpoint Probes (stdweb, no auth needed)

### freellmapi router (127.0.0.1:31415)
```bash
# Health check
GET http://127.0.0.1:31415/v1/models
# Specific model id validation (CASE-SENSITIVE)
GET http://127.0.0.1:31415/v1/models/<model_id>
# Response: 404 = model not found, 200 = good, 401 = auth missing
```

### Chat probe patterns (require auth)
```bash
# DeepSeek (auth: DEEPSEEK_API_KEY)
curl -X POST https://api.deepseek.com/v1/chat/completions \
  -H "Authorization: Bearer $key" -H 'Content-Type: application/json' \
  -d '{"model":"deepseek-chat","messages":[{"role":"user","content":"OK"}],"max_tokens":10}'
# 200 = alive, 402 = payment required (fund-or-drop), 429 = rate limited

# Mercury (auth: INCEPTION_AI_KEY)  
curl -X POST https://api.inceptionlabs.ai/v1/chat/completions \
  -H "Authorization: Bearer $key" -H 'Content-Type: application/json' \
  -d '{"model":"mercury-3","messages":[{"role":"user","content":"OK"}],"max_tokens":10}'
# 200 = healthy

# NVIDIA (auth: NVIDIA_API_KEY)
curl -X POST https://integrate.api.nvidia.com/v1/chat/completions \
  -H "Authorization: Bearer $key" -H 'Content-Type: application/json' \
  -d '{"model":"nvidia/nemotron-3.5-lightning-30b-a3b","messages":[{"role":"user","content":"OK"}],"max_tokens":10}'
# 200 = alive, 429 = rate limited, 404 = model not found
```

## Router Pool State Indicators

| Error | Meaning | Action |
|-------|---------|--------|
| `chain_exhausted` / 429 with `pausedKeyCount` | freellmapi pool depleted | Probe `auto` route; if healthy, keep one pinned freellmapi hop last; consider adding keys |
| `429 tokens for this period are used up` | g4f daily cap hit | Wait for reset (check `retry_after` seconds) |
| `Free model usage limit reached` | token limit exceeded | Billing cap hit; next available when day rolls over |

## Fallback Chain Health Checklist

1. **Probe each hop** with a short chat (512 tokens max) in order
2. **Mark failures** with reason: 401=auth, 402=payment, 404=id dead, 429=rate, 405=endpoint, timeout=latency
3. **Prioritize healthy hops** (200 responses) at chain front
4. **Limit freellmapi pins** — at most 1 pinned id, prefer `auto:reliable`
5. **Update DESIRED_FALLBACK_CHAIN** in `scripts/adjust_fallbacks.py` to match live order
6. **Verify** with `hermes fallback check --live` and one real chat probe
