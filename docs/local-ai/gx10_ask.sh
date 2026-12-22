#!/usr/bin/env bash
# gx10_ask.sh - ask a local model on gx10, under the model-lock lease.
#
#   gx10_ask.sh <model> "prompt" [max_tokens]
#
# model: arith   -> llama-server :8081 (qwen3-4b-instruct + 2 arithmetic LoRAs, 32k ctx)
#        draft   -> llama-server :8082 (qwen3-4b-q4_k_m + 0.6b speculative draft, 4k ctx)
#        <tag>   -> Ollama :11434, e.g. granite4:micro, qwen3:4b-instruct-2507-q4_K_M,
#                   qwen3-coder:30b-top6, gemma3:1b
#
# env: WAIT=0      seconds to wait for the lease (0 = fail fast, exit 75 if busy)
#      MAXTOK=256  completion budget
#      TEMP=0.2    temperature
#      TIMEOUT=300 curl budget
#
# Exit codes: 0 ok | 75 model busy (nothing was sent) | 1 call failed | 2 usage
#
# Why the lease: several agents share this GPU, and Ollama serialises per model, so two callers
# on the same model look like a hang. ~/bin/model-lock gives one writer at a time and records
# who holds it. This wrapper is the only supported way to call a model from a script.
set -euo pipefail

if [ $# -lt 2 ]; then
  sed -n '2,20p' "$0" | sed 's/^# \{0,1\}//'
  exit 2
fi

MODEL="$1"; PROMPT="$2"
MAXTOK="${MAXTOK:-${3:-256}}"
WAIT="${WAIT:-0}"; TEMP="${TEMP:-0.2}"; TIMEOUT="${TIMEOUT:-300}"

case "$MODEL" in
  arith) PORT=8081; MID="/home/eaguiar2015/build/gguf/qwen3-4b-instruct-q4km.gguf" ;;
  draft) PORT=8082; MID="/home/eaguiar2015/build/gguf/qt/qwen3-4b-q4_k_m.gguf" ;;
  *:*)   PORT=11434; MID="$MODEL" ;;
  *) echo "unknown model '$MODEL': use arith, draft, or an Ollama tag (it contains a colon)" >&2
     exit 2 ;;
esac

PAYLOAD=$(python3 - "$MID" "$PROMPT" "$MAXTOK" "$TEMP" <<'PY'
import json, sys
mid, prompt, max_tokens, temp = sys.argv[1], sys.argv[2], int(sys.argv[3]), float(sys.argv[4])
print(json.dumps({"model": mid,
                  "messages": [{"role": "user", "content": prompt}],
                  "max_tokens": max_tokens,
                  "temperature": temp,
                  "stream": False}))
PY
)

TMP=$(mktemp)
trap 'rm -f "$TMP"' EXIT
printf '%s' "$PAYLOAD" > "$TMP"

OUT=$(mktemp); ERR=$(mktemp)
trap 'rm -f "$TMP" "$OUT" "$ERR"' EXIT

# Run the call under the lease and keep ITS exit code: 75 must survive to the caller as 75.
set +e
~/"bin/model-lock" run "$MODEL" -w "$WAIT" -- \
  curl -s -m "$TIMEOUT" -H "Content-Type: application/json" \
       --data-binary @"$TMP" \
       "http://127.0.0.1:$PORT/v1/chat/completions" >"$OUT" 2>"$ERR"
rc=$?
set -e
if [ "$rc" -ne 0 ]; then
  cat "$ERR" >&2
  exit "$rc"
fi

python3 - "$OUT" <<'PY'
import json, sys
raw = open(sys.argv[1], encoding="utf-8", errors="replace").read()
try:
    d = json.loads(raw)
except Exception:
    sys.stderr.write(raw[:500] + "\n"); sys.exit(1)
if "error" in d:
    sys.stderr.write(str(d["error"])[:500] + "\n"); sys.exit(1)
print(d["choices"][0]["message"]["content"].strip())
PY
