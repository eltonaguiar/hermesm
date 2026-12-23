---
name: model-probe
description: Live probe model providers and API endpoints for fleet inventory. Replaces inline Python probing patterns.
version: 1.0.0
author: Hermes Agent
license: MIT
tags: [model, probe, provider, inventory, openai, anthropic, openrouter, groq, nvidia]
---

# Model Probe Helper

Efficiently probe model providers and API endpoints. Replaces repeated inline Python patterns for checking API availability.

## When to Use

- Checking if a provider key is valid
- Listing available models from a provider endpoint
- Verifying endpoint health before running benchmarks
- Checking FreeLLMAPI router routes

## Provider API Patterns

### OpenRouter (public catalog)

```bash
curl -s "https://openrouter.ai/api/v1/models" | python3 -c "import json,sys; d=json.load(sys.stdin); [print(m['id']) for m in d['data'][:20]]"
```

### NVIDIA NIM

```bash
curl -s -H "Authorization: Bearer $NVIDIA_API_KEY" "https://integrate.api.nvidia.com/v1/models" | python3 -c "import json,sys; print(json.dumps(json.load(sys.stdin)['data'], indent=2))"
```

### Groq

```bash
curl -s -H "Authorization: Bearer $GROQ_API_KEY" -H "User-Agent: Mozilla/5.0" "https://api.groq.com/openai/v1/models" | python3 -c "import json,sys; print([m['id'] for m in json.load(sys.stdin)['data']])"
```

### Ollama (local)

```bash
curl -s "http://localhost:11434/v1/models" | python3 -c "import json,sys; print([m['id'] for m in json.load(sys.stdin)['models']])"
```

### FreeLLMAPI Router (local)

```bash
curl -s "http://localhost:31415/v1/models" | python3 -c "import json,sys; models=json.load(sys.stdin); print([str(m) for m in models])"
```

## Generic Probe Script

Save as `tools/probe_models.py`:

```python
#!/usr/bin/env python3
import urllib.request, json, sys, os

def probe(endpoint, headers=None, timeout=10):
    headers = headers or {}
    try:
        req = urllib.request.Request(endpoint, headers=headers)
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.load(r), r.status
    except Exception as e:
        return {'error': str(e)}, 0

def main():
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument('endpoint', help='API endpoint URL')
    parser.add_argument('--key', help='API key env var name')
    parser.add_argument('--key-header', help='Header name for key (default: Authorization)')
    args = parser.parse_args()
    
    h = {}
    if args.key:
        key = os.environ.get(args.key)
        if key:
            h['Authorization'] = f'Bearer {key}'
        else:
            print(f'Key not found: {args.key}', file=sys.stderr)
    
    data, status = probe(args.endpoint, h)
    if status == 200:
        print(json.dumps(data, indent=2))
    else:
        print(f'Error {status}: {data}', file=sys.stderr)
        sys.exit(1)

if __name__ == '__main__':
    main()
```

Usage: `python3 tools/probe_models.py https://openrouter.ai/api/v1/models --key OPENROUTER_API_KEY`

## Windows Path Note

For local endpoints, use Windows-native paths: `http://localhost:11434/v1/models` not `http://127.0.0.1:11434/v1/models` (both work, but be consistent).

## Rate Limit Handling

Providers often return 429 with a `retryAtMs` field. When probing multiple providers:
1. Check status code first
2. If 429, note the retry time
3. For 401/403, note the key issue
4. For 500, the server may be down

## Free Tier Verification Pattern

Check pricing endpoint for true free status:

```bash
curl -s "https://<provider>/v1/pricing" | python3 -c "import json,sys; d=json.load(sys.stdin); free=[m for m in d.get('data',{}).get('models',{}).values() if m.get('input',0)==0 and m.get('output',0)==0]; print('Free models:', len(free))"
```