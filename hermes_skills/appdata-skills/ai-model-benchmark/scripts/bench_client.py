#!/usr/bin/env python3
"""Speed + smartness benchmark driver for OpenAI-compatible endpoints (Ollama, vLLM, Strata, LiteLLM).
Usage:
  python bench_client.py speed <base_url> <model> <out.json>    # TPS e2e (warmup + 3 measured)
  python bench_client.py mermaid <base_url> <model> <out.json>   # BROKENMERMAIDTEST-style fix task
"""
import json, sys, time, urllib.request, re, subprocess, os

SPEED_PROMPT = "Print the integers 1 through 200 separated by commas, without explanation."
SPEED_MAX_TOKENS = 220
VALIDATE_JS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "validate.mjs")

def call(base, model, messages, max_tokens=220, temperature=0.0, timeout=240):
    url = base.rstrip("/") + "/v1/chat/completions"
    body = {"model": model, "messages": messages, "temperature": temperature,
            "max_tokens": max_tokens}
    req = urllib.request.Request(url, data=json.dumps(body).encode(),
                                 headers={"Content-Type": "application/json"})
    t0 = time.time()
    with urllib.request.urlopen(req, timeout=timeout) as r:
        data = json.load(r)
    wall = time.time() - t0
    return data, wall

def speed(base, model, out):
    # warmup: first request after load is ~100x low, never measure it
    try:
        call(base, model, [{"role": "user", "content": "hi"}], max_tokens=8)
    except Exception as e:
        print(json.dumps({"error": f"warmup failed: {e}"}))
        return
    rows = []
    for i in range(3):
        data, wall = call(base, model, [{"role": "user", "content": SPEED_PROMPT}],
                          max_tokens=SPEED_MAX_TOKENS)
        usage = data.get("usage", {})
        comp = usage.get("completion_tokens", 0)
        tps = comp / wall if wall > 0 else 0
        timings = {}
        for key in ("prompt_per_second", "predicted_per_second"):
            t = data.get("timings", {}).get(key)
            if t is not None:
                timings[key] = t
        rows.append({"attempt": i+1, "wall_s": round(wall, 3),
                     "completion_tokens": comp, "tps_e2e": round(tps, 2),
                     "timings": timings,
                     "finish": data.get("choices", [{}])[0].get("finish_reason"),
                     "response_len": len((data.get("choices", [{}])[0].get("message", {}).get("content") or ""))})
    with open(out, "w") as f:
        json.dump({"base": base, "model": model, "prompt": SPEED_PROMPT,
                   "rows": rows}, f, indent=2)
    print(json.dumps({"base": base, "model": model, "rows": rows}, indent=2))

MERMAID_TASK = """You are fixing a broken Mermaid diagram. The file contains a <pre class=\"mermaid\"> block with an invalid diagram.
Task:
1. Diagnose the root cause of the parse error.
2. Output a corrected Mermaid diagram (must have: diagram type on line 1, at least 2 nodes, at least 1 edge).
Respond ONLY with:
DIAGNOSIS: <one sentence>
```mermaid
<corrected diagram>
```
"""

def mermaid(base, model, out):
    cases_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), "cases")
    results = []
    for fn in sorted(os.listdir(cases_dir)):
        if not fn.endswith(".html"):
            continue
        path = os.path.join(cases_dir, fn)
        raw = open(path, encoding="utf-8").read()
        m = re.search(r'<pre[^>]*class="mermaid"[^>]*>([\s\S]*?)</pre>', raw)
        diagram = m.group(1).strip() if m else raw
        messages = [{"role": "system", "content": "You are an expert at Mermaid diagrams."},
                    {"role": "user", "content": MERMAID_TASK + "\nFILE: " + fn + "\nDIAGRAM:\n" + diagram}]
        attempts = 0
        outcome = {"case": fn, "attempts": attempts, "diagnosis": None,
                   "corrected": None, "valid": False, "reason": None}
        while attempts < 3 and not outcome["valid"]:
            attempts += 1
            try:
                data, wall = call(base, model, messages, max_tokens=2048, timeout=300)
            except Exception as e:
                outcome["reason"] = f"api_error: {e}"
                break
            content = data.get("choices", [{}])[0].get("message", {}).get("content", "")
            mm = re.search(r'```mermaid\s*\n?([\s\S]*?)```', content)
            corrected = mm.group(1).strip() if mm else None
            if not corrected:
                mm2 = re.search(r'(flowchart|graph|sequenceDiagram|classDiagram)\b[\s\S]*', content)
                if mm2:
                    corrected = mm2.group(0).split("\n\n")[0].strip()
            outcome["attempts"] = attempts
            outcome["corrected"] = corrected
            if not corrected:
                outcome["reason"] = "no mermaid block in response"
                continue
            v = subprocess.run(["node", VALIDATE_JS, "-"], input=corrected,
                               capture_output=True, text=True, timeout=60)
            try:
                vr = json.loads(v.stdout.strip().splitlines()[-1])
            except Exception:
                outcome["reason"] = f"validator_error: {v.stderr[:150]}"
                break
            if vr.get("parseOk") and vr.get("hasType") and vr.get("nodeCount", 0) >= 2 and vr.get("edgeCount", 0) >= 1:
                outcome["valid"] = True
            else:
                outcome["reason"] = f"invalid: {vr.get('parseErr','')[:120]}"
                messages.append({"role": "assistant", "content": content})
                messages.append({"role": "user", "content": "That diagram is still invalid: " + outcome["reason"] + ". Output a corrected version."})
        results.append(outcome)
    with open(out, "w") as f:
        json.dump(results, f, indent=2)
    print(json.dumps(results, indent=2))

if __name__ == "__main__":
    kind, base, model, out = sys.argv[1], sys.argv[2], sys.argv[3], sys.argv[4]
    if kind == "speed":
        speed(base, model, out)
    else:
        mermaid(base, model, out)
