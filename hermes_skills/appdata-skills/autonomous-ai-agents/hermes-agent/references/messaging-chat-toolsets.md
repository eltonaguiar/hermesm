# Messaging toolsets in the dashboard chat

## Task class

The dashboard chat at :9119/chat?profile=default runs hermes --tui inside a PTY. The agent there can only call tools that resolve through platform_toolsets.cli -> hermes-cli -> _HERMES_CORE_TOOLS in toolsets.py. If a messaging platform (WhatsApp, Telegram, Slack, Discord, …) works in the gateway but the chat agent says it has no idea about it, the cross-platform send_message tool is likely missing from _HERMES_CORE_TOOLS.

## Procedure

1. Confirm the gateway sees the platform as connected.
   cat ~/.hermes/gateway_state.json
   # look for platforms.<name>.state == "connected"
   hermes gateway status

2. Confirm WhatsApp is paired.
   ls ~/.hermes/platforms/whatsapp/session
   # expect creds.json, session-*.json, device-list-*.json, pre-key-*, tctoken-*
   # empty directory = not paired; run hermes whatsapp and scan the QR.

3. Check config routes the cli platform to hermes-cli.
   grep -A5 '^platform_toolsets:' ~/.hermes/config.yaml
   # cli: must list hermes-cli

4. Check _HERMES_CORE_TOOLS contains send_message in BOTH copies.
   # Source copy:
   grep -n 'send_message' ~/.hermes/hermes-agent/toolsets.py
   # Installed copy (the one actually running):
   grep -n 'send_message' ~/.hermes/installs/*/environments/*/workspace/toolsets.py
   send_message must appear in _HERMES_CORE_TOOLS in both. The installed copy can diverge from the source — do not assume they match.

5. If send_message is missing from the installed copy, add it.
   The entry belongs after "manage_connections" and before the closing ] of _HERMES_CORE_TOOLS:
   # Cross-platform messaging: send to WhatsApp, Telegram, Discord, Slack, etc.
   "send_message",
   Use patch (not echo/heredoc) to avoid WinError 206 on Windows.

6. Confirm send_message_tool.py registers it as agent-callable.
   # Source copy:
   grep -n 'registry.register' ~/.hermes/hermes-agent/tools/send_message_tool.py
   # Installed copy:
   grep -n 'registry.register' ~/.hermes/installs/*/environments/*/workspace/tools/send_message_tool.py
   The tool file must import registry, drop any intentional-exclusion comment, define SEND_MESSAGE_SCHEMA, and call registry.register(send_message_tool). Without this, the TUI agent can't invoke send_message even when it's in _HERMES_CORE_TOOLS.
   If missing, add the import + SEND_MESSAGE_SCHEMA + registry.register call using patch.

7. If either file needed a change, patch both source and installed copies so they stay in sync.

8. Verify the tool imports.
   python -c "from tools.send_message_tool import send_message_tool; print(callable(send_message_tool))"

9. Restart the gateway after patching either file.
   hermes gateway restart --yes
   The dashboard runs inside the gateway process context; a running session caches toolsets at creation and won't pick up the change until the gateway restarts.

10. Send a WhatsApp message from chat.
   {"action": "send", "target": "whatsapp:+16474546666", "message": "..."} or {"action": "list"}.

## Pitfalls

- Installed and source toolsets.py diverge. The copy under installs/*/environments/*/workspace/ is what the running process imports; the source under hermes-agent/ is what you edit first. Always patch the installed copy, not just the source.
- platform_toolsets.cli must include hermes-cli. If it lists only a subset or a different composite, _HERMES_CORE_TOOLS never loads and send_message is unavailable regardless of toolsets.py.
- Gateway must be running. The dashboard does not start the messaging gateway; hermes gateway run (or the installed service) must be active with WhatsApp in connected state.
- Do not hand-edit config.yaml for toolset changes. Use hermes config set or the patch tool — a bad indent corrupts the file and breaks the live gateway.
- No && / || chaining on Windows PowerShell 5.1. Use separate statements or if ($?) when running multiple Hermes commands.
- send_message was already in _HERMES_CORE_TOOLS in the source tree. If you see it there but chat still lacks WhatsApp, the installed copy is the one missing it — patch the installed copy.

## Verification targets

- gateway_state.json: platforms.whatsapp.state == "connected", needs_attention == false
- platforms/whatsapp/session/ is non-empty (paired)
- platform_toolsets.cli contains hermes-cli
- _HERMES_CORE_TOOLS contains send_message in both source and installed toolsets.py
- from tools.send_message_tool import send_message_tool succeeds
- Chat can call {"action": "list", "target": "whatsapp"} and get targets back