# Proving behavioural claims: silence, liveness, keyless access

Depth for `regression-test-verification`. Hashes and paths prove a file did not change; these checks prove a script
still behaves the way its own docstring says. They are worth writing because the failure mode they catch is not a
crash — it is a job that keeps running, keeps writing output, and has quietly lost its inputs.

## The three claim shapes, and what a permissive check looks like

| claim | naive check (passes when broken) | correct check |
|---|---|---|
| "silent unless something is wrong" | run it once, see empty stdout | healthy input → empty stdout AND exit 0; stubbed failure → specific alert text AND propagated exit |
| "uses the local router" | `urlopen(base)` raises nothing | POST/GET the exact path with the credential the working tools use; assert 200 and parse the payload |
| "runs keyless" | any HTTP response, or `status < 500` | GET the exact path it names with NO credential; only a 200 passes, 401/403 fails naming the line |

Two of these failed on first implementation and reported green. `router_up()` returned true because `/` served a UI
page while the API answered 401; the keyless rule inherited that leniency and let a planted false claim through. A
check written to confirm rather than to falsify will do this every time.

## Two directions, or it proves nothing

A silence claim is one half of a contract. The other half is that it speaks when it should. Test both against stubbed
inputs in the same harness, and make each pair one named case:

```
healthy input  -> stdout == "" and rc == 0
failing input  -> expected alert substring present and rc == expected non-zero
```

A watchdog whose alert branch is deleted passes every silence test ever written. A watchdog that chatters on health
still exits 0, so no exit-code check notices either. Only the pair discriminates.

## Harness recipes that actually intercept

- **Module-level scripts that execute on import** (`main()` at the bottom, `if __name__ == "__main__"` optional):
  `exec(compile(src, name, "exec"), {"__name__": "probe"})` and substitute any module the body imports via
  `sys.modules` for the duration. Injecting `{"subprocess": stub}` into that namespace does nothing — the body's own
  `import subprocess` rebinds the name over your stub.
- **Package-shaped fakes:** a fake MQTT client needs `paho`, `paho.mqtt` and `paho.mqtt.client` all present in
  `sys.modules`, with the leaf carrying the class. A bare `sys.modules["paho.mqtt.client"] = types.SimpleNamespace(...)`
  fails at the inner import.
- **Scripts whose module body runs the work:** give them a stub input tree instead. Point the env var or a copied
  source's constant at a tmpdir holding a fake tool that exits 0 or 7 on demand; assert the wrapper's stdout line and
  the propagated exit code. This is the only honest way to test exit-code propagation — the wrapper's whole job is that
  code.
- **Real directories beat path predicates.** If the code does `os.path.isfile(p)` then `open(p)`, stubbing only the
  predicate raises `FileNotFoundError`. Build `tmp/CONTEST/<entry>/picks.json` for real; stub only the network.
- **Sleep and polling:** patch the module's `time.sleep` to a no-op before calling `main()`, or a 12-second MQTT window
  turns into a slow test that times out under load.

## Leftovers that make the next run lie

- Probe entries left in a generated record come back as `CHANGED` on the next generation and make the following test
  read as a real finding. Prune the probe from the canonical, then run the generator twice to confirm idempotence.
- A test that mutates a live script to prove the check fires must restore from a copy taken before the edit and re-run
  the suite afterwards; assert the restored run is green, not just that the mutation failed.

## Worked example: the mutation that proves a silence test

Add one unconditional `print(...)` to the healthy path of the script under test, run the suite, expect a failure naming
that exact case (measured: `FAIL hyper_tick prints nothing on a healthy tick <- hyper_tick: tick done`), restore, and
confirm the full set is green again. A silence suite that has never failed is indistinguishable from a suite that
tests nothing — the planted chatter is what separates them.
