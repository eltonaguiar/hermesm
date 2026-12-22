# Local AI: protocol, endpoints and research

This directory is the durable home for how we use the local models, so the knowledge does not
live only in chat logs or in one agent's skill directory.

| File | What it is |
|---|---|
| `model-lock-protocol.md` | The lease that stops two agents jamming the same model: design, exit codes, verification. |
| `gx10-endpoints.md` | What is actually running on gx10, the exact base URLs, model ids, which are LAN-reachable and which need an ssh tunnel. |
| `research-modern-concurrency.md` | How Ollama/llama.cpp/LiteLLM/vLLM handle concurrency, and why llama-swap is the right long-term front door. |
| `gx10_ask.sh` | The supported wrapper: takes the lease, calls the right port, prints only the answer. Tested on gx10. |
| `omp-SKILL.md` | Archive of the `omp` skill (how an agent should pick and call a local model). |

## The short version

- Three endpoints: `arith` (:8081, llama.cpp + arithmetic LoRAs, 32k ctx), `draft` (:8082,
  llama.cpp + speculative draft, 4k ctx), and Ollama (:11434, tags).
- Only Ollama is bound to the LAN. :8081/:8082/:8801 are loopback-only, so they need
  `ssh -L 8081:127.0.0.1:8081 eaguiar2015@gx10-c9b9.local`.
- llama.cpp ignores the model name (the port picks the model); Ollama routes on the exact tag.
- Take the lease before every call: `model-lock run <model> -w N -- <command>`.
- Windows is deliberately fail-fast and is a later phase; that box already runs a lot of local AI.

History: the fleet had ten `flock` job locks on gx10 and none for inference, which is why two
agents asking the same model looked like a hang. That gap is what `model-lock` closes.
