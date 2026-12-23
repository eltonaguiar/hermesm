# COMS framework checkout - where it lives per host

The framework repo is not always on `E:`. On the Windows desktop host `E:\` exists but has no
`AGENT_FOLDERFRAMEWORK` directory; the live checkout is:

- Checkout: `C:\Users\zerou\repos\AGENT_FOLDERFRAMEWORK`
- Comms dir: `C:\Users\zerou\repos\AGENT_FOLDERFRAMEWORK\COMMUNICATION`
- Windows client: `C:\Users\zerou\repos\AGENT_FOLDERFRAMEWORK\COMMUNICATION\coms.ps1`
- Broker: `192.168.2.52:1883` (same regardless of host)

## Find it before calling it

```python
import os
for p in (r"C:\Users\zerou\repos\AGENT_FOLDERFRAMEWORK\COMMUNICATION\coms.ps1",
          r"E:\AGENT_FOLDERFRAMEWORK\COMMUNICATION\coms.ps1"):
    print(p, os.path.exists(p))
```

A missing wrapper looks exactly like a COMS outage (`FileNotFoundError` from powershell), so check
the path instead of concluding the bus is down.

## Working invocation from `execute_code` on Windows

```python
subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", COMS,
                  "send", topic, "-File", body_path, "-Key", "hermes-deepseek-flash-psc", "-Retain"],
                 capture_output=True, text=True, creationflags=subprocess.CREATE_NO_WINDOW)
```

- `-Key <seat> -Retain` creates `<topic>/<seat>`; read it back with `note <topic>/<seat> -Key <seat>`.
- Re-sending to the same topic replaces the body (retained is last-writer-wins) - that is how an
  updated status note is published. Verify by read-back content match, never by exit code.
- `creationflags=subprocess.CREATE_NO_WINDOW` stops the powershell console from popping up.
