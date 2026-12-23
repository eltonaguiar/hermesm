# Direct-provider fallbacks (verified 2026-12-06)

When the FreeLLMAPI router (:31415) is in deep 429 cooldown, call providers directly instead of swapping models on the same rate-limited router. Keys + base_urls live in `C:\Users\zerou\Desktop\freellmapi-keys.csv` (columns: platform,key,label,base_url).

## Verified warm + tool-calling capable (probe "1+1 -> 2" AND get_weather tool call)
| Provider | Model(s) | Base URL |
|---|---|---|
| api.deepinfra.com | deepseek-ai/DeepSeek-V4-Flash, deepseek-ai/DeepSeek-V3.2 | https://api.deepinfra.com/v1/openai |
| api.axforge.ai | qwen3.8-27b, glm-5.3-flash | https://api.axforge.ai/v1 |
| developer.amd.com.cn | DeepSeek-V4.1-Flash | https://developer.amd.com.cn/radeon/api/v1 |
| api.tokenlab.amd.com | DeepSeek-V4.1-Flash | https://api.tokenlab.amd.com/v1 |
| api.radium.cloud | hal-2.0 | https://api.radium.cloud/v1 |
| tokenharbor.ai | deepseek-v4-flash:free | https://tokenharbor.ai/v1 |

## Vision-capable verified (OCR'd dashboard image, ~2-5s)
- api.axforge.ai qwen3.8-27b (full 2 lines, 4.2s)
- developer.amd.com.cn / api.tokenlab.amd.com DeepSeek-V4.1-Flash (full 2 lines, 2-6s)
- api.deepinfra.com google/gemini-3.5-flash (full 2 lines, 2.0s)

## Dead at test time (do not retry without re-probing)
- cerebras / runcrate / tokenharbor(non-free) / numes / sandbase / ccodes: 402 no credits
- meganova / vercel-gateway / vlm.run / dashscope / Google-native / mistral / tokenrouter: 403 entitlement
- openrouter 401, subq 401, zhipu 429, grok-4.7/grok-4.3/step/nemotron 404, grok-3 404
- qwen4-max, hy4-flash, ernie-5.5 (empty responder - ignore)
