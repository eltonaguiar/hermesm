# Vision image requests through :31415

Use when you must "see" a screenshot/image but the built-in vision API is unavailable
(e.g. 401 auth errors). The router is an OpenAI-compatible multimodal endpoint.

## Python recipe (urllib, no extra deps)

```python
import base64, json, urllib.request, urllib.error

IMG = r"C:\path\to\image.png"
KEY = open(r"C:\Users\zerou\diag\keys\freellm.key", encoding="utf-8").read().strip()

with open(IMG, "rb") as f:
    b64 = base64.b64encode(f.read()).decode()
data_url = "data:image/png;base64," + b64

body = {
    "model": "qwen3.8-27b",   # or "deepseek-v4.1-flash-1017"
    "messages": [{"role": "user", "content": [
        {"type": "text", "text": "Describe exactly what is shown in this screenshot.\n                    List every readable text label in reading order, flag OCR confusion."},
        {"type": "image_url", "image_url": {"url": data_url}},
    ]}],
    "max_tokens": 1600,
    "temperature": 0.0,
}
req = urllib.request.Request("http://127.0.0.1:31415/v1/chat/completions",
    data=json.dumps(body).encode(),
    headers={"Authorization": "Bearer " + KEY, "Content-Type": "application/json"})
with urllib.request.urlopen(req, timeout=240) as r:
    d = json.loads(r.read())
print(d["choices"][0]["message"]["content"])
print("SERVED:", d.get("model"))  # never trust the requested id as provenance
```

## Measured model status (2026-12-06)

| requested id | result |
|---|---|
| `qwen3.8-27b` | works; served `qwen/qwen3.8-27b` |
| `deepseek-v4.1-flash-1017` | works; served same id |
| `glm-5.3-flash` | HTTP 429 `vision_quota_exhausted` (cooldown, retryAtMs) |

## Pitfalls

- Vision quota is tracked separately from text quota. A 429 with
  `vision_quota_exhausted` means the VISION pool is exhausted — text calls keep working.
  Rotate to another vision-capable id instead of retrying the same one.
- Read the response `model` field; the router may substitute a different upstream.
- Keep `max_tokens` generous (1600+) — descriptions of dense screenshots truncate.
- The image ships as a data URL in the request; PNG works, keep it reasonable in size.
