#!/usr/bin/env python3
"""Combined speed + smarts + efficiency benchmark (BROKENMERMAIDTEST protocol).

Runs one model through: (1) speed bench (220-token decode protocol, temp 0),
(2) the 6 broken-mermaid repair cases with <=3 attempts each, validating every
fix with the REAL parser (mermaid@10.9.1, see scripts/validate.mjs).

Output: JSON list of per-model records with tps_mean/tps_range/solved/attempts_mean
/total_time_s/details — load straight into the HTML generator's results/.

Usage:
  python combined_bench.py [validator_path] model1 model2 ...
  # validator_path defaults to the sibling validate.mjs in this skill dir

Key behavior encoded from live sessions:
  - Sends top-level "think": false for every model (qwen3-family returns EMPTY
    response otherwise — the reasoning tokens consume the whole budget).
  - Retries each case once at reduced max_tokens on HTTP 500 (Ollama flake under
    long generations; verify against %LOCALAPPDATA%/Ollama/server.log).
  - A case that returns prose with no fence is scored no_fence (budget
    exhaustion from over-explaining), NOT solved:false-by-wrong-answer.
"""
import json, re, subprocess, sys, time, urllib.request

VALIDATOR = sys.argv[1] if len(sys.argv) > 1 and not sys.argv[1].startswith(('qwen', 'llama', 'gemma', 'hermes', 'command', 'granite', 'deepseek')) else None
if VALIDATOR is None:
    VALIDATOR = r"C:\Users\zerou\AppData\Local\hermes\skills\ai-model-benchmark\scripts\validate.mjs"
MODELS = sys.argv[1:] if VALIDATOR is None else sys.argv[2:]
if not MODELS:
    MODELS = ["qwen3:4b", "gemma3:4b", "qwen3:8b", "hermes3:8b",
              "command-r7b", "granite3.3:8b", "qwen2.5-coder:7b"]

CASES = {
    "case-a-unquoted-parens": (
        "flowchart TD\n    E[Synchronous REST<br/>RESTMessageV2.execute()] --> D{OK?}\n    D -->|No| F[Retry]"
    ),
    "case-b-unbalanced-brackets": "flowchart LR\n    A[Start --> B[End]",
    "case-c-unclosed-subgraph": (
        "graph TD\n    subgraph A\n      A1-->A2\n    A1[Start]\n    A2[End]"
    ),
    "case-d-type-not-line1": "\n%% leading comment\nflowchart TD\n    A[Start] --> B[End]",
    "case-e-pipe-in-label": (
        "flowchart TD\n    E[Synchronous REST | RESTMessageV2.execute()] --> D{OK?}\n    D -->|No| F[Retry]"
    ),
    "case-f-raw-jekyll": "%% pipeline overview\nflowchart TD\n    A[Start] --> B[End]",
}

FIX_PROMPT = """You are a mermaid@10.9.1 expert. A GitHub Pages file renders a broken
mermaid diagram (mermaid 10.9.1 reports 'Syntax error in text' or no SVG).

Broken mermaid block:
------------------
{block}
------------------

Root cause (one short sentence): [you state it]

Task: Output a SINGLE fenced code block (```mermaid ... ```) containing the
COMPLETE corrected mermaid diagram. Requirements:
- At least 2 nodes and 1 edge (an empty `flowchart TD` is NOT acceptable).
- The diagram type keyword (flowchart/graph) on line 1, no leading blank line or comment.
- ASCII text only; balanced brackets/parens; any label containing parens `()` or a
  pipe `|` must be QUOTED: `E["label with (parens) or | pipe"]`.
- Must parse cleanly under mermaid@10.9.1 and render a visible diagram.

Output ONLY the fence + diagram. No prose after the fence."""


def validate(block):
    try:
        p = subprocess.run(["node", VALIDATOR, block], capture_output=True, text=True, timeout=60)
        return json.loads(p.stdout.strip())
    except Exception as e:
        return {"ok": False, "err": f"validator error: {e}"}


def extract_fence(answer):
    m = re.findall(r"```(?:mermaid)?\s*\n(.*?)\n```", answer, re.S)
    if m:
        return m[0].strip()
    for line in answer.strip().splitlines():
        if line.strip():
            first = line.strip().split()[0]
            if first in ("flowchart", "graph", "sequenceDiagram", "classDiagram", "stateDiagram"):
                return answer.strip()
            break
    return None


def ollama_generate(model, prompt, max_tokens=800, temp=0.2):
    body = json.dumps({
        "model": model, "prompt": prompt, "stream": False, "think": False,
        "options": {"num_predict": max_tokens, "temperature": temp, "top_p": 0.9},
    }).encode()
    req = urllib.request.Request("http://127.0.0.1:11434/api/generate", data=body,
                                 headers={"Content-Type": "application/json"})
    t0 = time.time()
    with urllib.request.urlopen(req, timeout=300) as r:
        d = json.loads(r.read().decode())
    return d.get("response", ""), time.time() - t0


def mermaid_fix(model, block):
    """Return (solved, attempts, total_time, last_reason)."""
    attempts = 0
    t_total = 0.0
    for i in range(3):
        attempts += 1
        try:
            answer, dur = ollama_generate(model, FIX_PROMPT.format(block=block))
        except Exception:
            # Ollama 500 flake under long generations: retry once at reduced budget.
            try:
                answer, dur = ollama_generate(model, FIX_PROMPT.format(block=block), max_tokens=300)
            except Exception:
                return False, attempts, t_total, "server_error"
        t_total += dur
        fixed = extract_fence(answer)
        if not fixed:
            continue  # prose-only answer = budget exhaustion, keep trying / count as no_fence
        if validate(fixed).get("ok"):
            return True, attempts, t_total, "ok"
    return False, attempts, t_total, "no_fence"


def speed_bench(model, n=220):
    prompt = ("Write a 220-word structured essay on how diffusion language models generate multiple tokens in parallel, "
              "with a title, intro, and 3 numbered sections with bold headings.")
    ollama_generate(model, "hi", max_tokens=8)  # warmup
    tps_list = []
    for _ in range(3):
        body = json.dumps({"model": model, "prompt": prompt, "stream": False, "think": False,
                           "options": {"num_predict": n, "temperature": 0.0}}).encode()
        req = urllib.request.Request("http://127.0.0.1:11434/api/generate", data=body,
                                     headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=300) as r:
            dd = json.loads(r.read().decode())
        ec = dd.get("eval_count") or 0
        ed = dd.get("eval_duration") or 0
        tps_list.append(ec / (ed / 1e9) if ed else 0)
    return round(sum(tps_list) / len(tps_list), 1), (round(min(tps_list), 1), round(max(tps_list), 1))


def run_model(model):
    print(f"\n=== {model} ===", flush=True)
    try:
        tps, rng = speed_bench(model)
        print(f"  speed: {tps} TPS ({rng[0]}–{rng[1]})", flush=True)
    except Exception as e:
        print(f"  speed ERR: {e}", flush=True)
        tps, rng = None, None
    solved, attempts_total, time_total, details = 0, 0, 0.0, {}
    for cname, block in CASES.items():
        ok, att, tt, reason = mermaid_fix(model, block)
        details[cname] = {"solved": ok, "attempts": att, "time_s": round(tt, 1), "reason": reason}
        solved += 1 if ok else 0
        attempts_total += att
        time_total += tt
        print(f"  {cname}: {'OK' if ok else 'FAIL'} ({att} attempts, {tt:.1f}s, {reason})", flush=True)
    print(f"  smarts: {solved}/6, mean attempts {round(attempts_total/len(CASES), 2)}, total {time_total:.1f}s", flush=True)
    return {"model": model, "tps_mean": tps, "tps_range": rng,
            "solved": solved, "cases": len(CASES),
            "attempts_mean": round(attempts_total / len(CASES), 2),
            "total_time_s": round(time_total, 1), "details": details}


if __name__ == "__main__":
    out = []
    for m in MODELS:
        try:
            out.append(run_model(m))
        except Exception as e:
            print(f"{m} FATAL: {e}", flush=True)
    print(json.dumps(out, indent=2))
