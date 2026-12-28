---
name: gx10-browser-agy
description: "Dispatch an agy swarm on the gx10 Linux box and drive browser tasks on gx10 Chrome (GX10_PRIME via Windows relay, browseos-neo-blue via SSH). Covers login checks and ready prompts."
version: 1.0.0
author: Hermes Agent
license: MIT
platforms: [windows, linux]
metadata:
  hermes:
    tags: [gx10, agy, swarm, browse, opencode, chrome, browser, offload]
    category: autonomous-ai-agents
---

# gx10 offload: agy swarm + browser tasks

Verified 2026-12-28. Use this when you need to offload agent work to gx10, or drive
the Chrome browser running on gx10.

## Facts (verified)

| Thing | Value |
|---|---|
| gx10 LAN / Tailscale | `192.168.2.52` / `100.125.17.75` |
| gx10 user / host | `eaguiar2015` / `gx10-c9b9` |
| Windows host Tailscale | `100.71.121.119` (user `zerou`) |
| Browser on gx10 | plain Google Chrome `/opt/google/chrome/chrome` + browse extension. NOT BrowserOS. |
| gx10 relay | `127.0.0.1:19988` on gx10, browser id/name `browseos-neo-blue` (old label). Use over SSH only. |
| Windows relay | `0.0.0.0:19988` (Tailscale `100.71.121.119:19988`), browser id `gx10-prime`, name `GX10_PRIME`. Same gx10 Chrome. Use directly on Windows. |
| gx10 browse | v0.5.2 at `/home/eaguiar2015/.local/bin/browse` |
| agy on gx10 | 1.6.4; swarm runner `/home/eaguiar2015/.local/bin/agy_swarm.py` |

Both relays and both browser names work at the same time. The same Chrome extension is
paired to both relays.

TRAPS:
- Do NOT re-add `ssh -L 100.71.121.119:19988:127.0.0.1:19988 ...`. It steals the GX10_PRIME
  relay connection on 100.71.121.119:19988.
- Do NOT kill the Windows relay on 0.0.0.0:19988. It carries GX10_PRIME.
- Direct network access to `http://192.168.2.52:19988` from another host does not work:
  the relay rejects non-loopback requests and the CLI always uses `127.0.0.1:19988` on its
  own host. Use SSH for the gx10 relay.
- `browse status` on Windows checks 127.0.0.1:19988. A 401/403 there means a stale tunnel or
  port conflict, not that the gx10 browser is dead.

## A. Dispatch a gx10 agy swarm

`agy_swarm.py` is the headless agy native swarm runner on gx10 (state in `~/.agy_swarm_gx10/`).
`agy_swarm.py` uses the litellm gateway env (`~/.config/agy-litellm/env`). Bare `agy` is not
authenticated for non-interactive SSH.

Launch:

```bash
ssh -o BatchMode=yes eaguiar2015@192.168.2.52 \
  'python3 ~/.local/bin/agy_swarm.py launch "TASK TEXT" --name mytask --model freellmapi-auto'
```

Long task text (no nested quote problems):

```bash
scp prompt.txt eaguiar2015@192.168.2.52:/tmp/prompt.txt
ssh -o BatchMode=yes eaguiar2015@192.168.2.52 \
  'python3 ~/.local/bin/agy_swarm.py launch "$(cat /tmp/prompt.txt)" --name mytask --model freellmapi-auto'
```

Monitor / stop:

```bash
ssh -o BatchMode=yes eaguiar2015@192.168.2.52 'python3 ~/.local/bin/agy_swarm.py list'
ssh -o BatchMode=yes eaguiar2015@192.168.2.52 'python3 ~/.local/bin/agy_swarm.py status --lines 40'
ssh -o BatchMode=yes eaguiar2015@192.168.2.52 'python3 ~/.local/bin/agy_swarm.py status <ID> --lines 40'
ssh -o BatchMode=yes eaguiar2015@192.168.2.52 'python3 ~/.local/bin/agy_swarm.py kill <ID|all>'
```

Single agy run with a prompt file:

```bash
ssh -o BatchMode=yes eaguiar2015@192.168.2.52 '~/.local/bin/agy-litellm < /tmp/prompt.txt'
```

For parallel work: launch several named swarms (`--name task1`, `--name task2`, ...), then
poll `list`. Always use full paths (`~/.local/bin/...`); non-interactive SSH does not source
`~/.profile`. Pipe prompts via stdin or "$(cat file)".

## B. Drive browser tasks on gx10 from Windows (GX10_PRIME)

```bash
browse status --json
browse tabs
timeout 45 browse navigate --browser gx10-prime "https://chat.qwen.ai/"
browse snapshot --tab <TAB>
timeout 20 browse eval --tab <TAB> --expression 'JSON.stringify(document.body.innerText.slice(0,1000))'
browse fill <ref> "your message" --tab <TAB>
timeout 10 browse press Enter --tab <TAB>
browse eval --tab <TAB> --expression 'JSON.stringify(document.body.innerText.slice(-2000))'
browse tabs close --tab <TAB>
```

Rules: pass `--browser gx10-prime` to navigate; pass `--tab <TAB>` to every later call.
Use `timeout` on navigate and eval. eval must return JSON (`JSON.stringify(...)`). Re-snapshot
after page change because refs go stale.

Login check before asking a site anything:

```bash
browse eval --tab <TAB> --expression 'JSON.stringify({url:location.href,title:document.title,login:/Sign in|Log in|登录/i.test(document.body.innerText),len:document.body.innerText.length})'
```

If `login` is true or the composer textbox is missing: stop and ask the user to open the site
in the gx10 browser and log in. Do not try to handle passwords. Re-check after they log in.

Known sites: `https://chat.qwen.ai/`, `https://chat.deepseek.com/`,
`https://mimo.mi.com/studio/#/c`, `https://freellmapi.dev/`.
Verified 2026-12-28: Qwen answered a test question; DeepSeek and FreeLLMAPI tabs were open.
MiMo not tested yet.

## C. Drive the gx10 relay browser over SSH (browseos-neo-blue)

```bash
ssh -o BatchMode=yes eaguiar2015@192.168.2.52 'export PATH=$HOME/.local/bin:$PATH; timeout 45 browse navigate --browser browseos-neo-blue "URL"'
ssh -o BatchMode=yes eaguiar2015@192.168.2.52 'export PATH=$HOME/.local/bin:$PATH; timeout 20 browse eval --tab <TAB> --expression "JSON.stringify(document.body.innerText.slice(0,1000))"'
```

Check first: same ssh wrapper with `browse status --json` and `browse tabs`.

## D. Ready prompts

AI chat tab (Qwen/DeepSeek/MiMo):

```text
You are the assistant open in this tab. Answer the question below in plain text.
Rules: be short (under 200 words), no markdown tables, and finish with one line
that starts with "SUMMARY:".

QUESTION: <your question here>
```

Send: `browse fill <ref> "..." --tab <TAB>`, `browse press Enter --tab <TAB>`,
then read: `browse eval --tab <TAB> --expression 'JSON.stringify(document.body.innerText.slice(-2000))'`.

gx10 agy swarm worker:

```text
Work only inside <workspace path on gx10>. Do not run git push, do not post anywhere.
Task: <one clear task>. Use simple English. Check your result before you report.
Report: files changed, exact commands run, what passed, what failed, and what is still open.
```

## E. Hermes menu

In the hermesm repo, the Hermes menu has an option:
`GX10 offload: agy swarm + browser tasks (commands, prompts, login help)`.
It shows all of this in one place.

## F. COMS references

- How-to: `notes/kilocode-buffy-gx10-browser-command-20261228`
- Correction: `notes/kilocode-buffy-gx10-browse-correction-20261228`
- Publish: `COMS_BROKER=127.0.0.1 python C:/Users/zerou/diag/coms_pub_safe.py <topic> "" <file>`
