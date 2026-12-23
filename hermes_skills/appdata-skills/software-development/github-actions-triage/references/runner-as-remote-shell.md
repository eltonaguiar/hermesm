# Reaching a machine that only has a CI runner

Use when a host must be inspected or changed and the only channel in is its self-hosted
Actions runner — no sshd listening, no WinRM, firewall closed, or nobody available to sit
at it. The runner is a real execution channel on that machine; treat it as the shell.

## 1. Read reality before planning

Have one job report identity, privilege, and what is already installed and listening:
host name, `whoami`, whether the process is elevated, whether the account is in the
Administrators group, `Get-Service` for the thing you want, and the listener count on the
port. Two lines decide the whole approach:

- **`elevated: False` on an account that IS in Administrators** — a filtered token. It
  cannot install capabilities, cannot write under `C:\ProgramData`, cannot start a service.
- **elevated: True** — the ordinary install path applies, and none of the rest of this
  note is needed.

## 2. Non-elevated Windows: elevation is not available, stop probing for it

Check each of these **once**, then move on. They fail in ways that look fixable and are not:

| route | what you get |
|---|---|
| optional-capability install | `The requested operation requires elevation.` |
| scheduled task with highest run level | `ERROR: Access is denied.` — registering it is itself an admin action |
| a sudo shim | may exist as a binary but be disabled by policy |
| WinRM ports | refused |

Credentials do not change any of it: an interactive-elevation prompt needs a console, a
credential-bound spawn yields another *unelevated* token, and the task registration above
is admin-gated. If the goal can only be met by a Windows service, the honest answer is that
it needs one interactive consent on that machine — say so once, with a paste-ready block
(see 4), instead of cycling through escalation attempts.

## 3. The route that does work: a Linux sshd inside WSL

WSL gives root on the machine without touching Windows privilege, and WSL2 mirrored
networking publishes listeners on the host's LAN address, so there is no port-proxy entry
and no firewall rule to add. Confirm `wsl -d <distro> -u root -- id` returns `uid=0`.

As root inside WSL, the shape is: ensure the OpenSSH server package, place the authorised
public key for root with correct ownership and mode, allow the login in sshd's config,
create `/run/sshd`, and enable the unit so it returns after a WSL restart.

Verify from a **second host**, in this order — a listener is not a login:

1. TCP connect to the port succeeds;
2. key authentication actually succeeds and prints the remote `hostname`;
3. `systemctl is-enabled` and `is-active` both report enabled/active.

State the limits when handing it over: it is the Linux side (a Linux shell with `/mnt/c`
at the user's non-elevated rights), it is dead whenever WSL is not running, and it does
not accept Windows credentials.

## 4. Commands handed to a human must carry their own identity guard

The expensive failure is not a wrong command — it is a correct command run on the wrong
machine and reported as success. Put the assertion **inside** the block as its first
statement, and make it refuse rather than warn: compare `$env:COMPUTERNAME` against the
expected host and `return` when it differs.

Use `$env:COMPUTERNAME`, not a bare hostname call: bundled tooling and PATH problems can
make the hostname binary itself fail, which turns the guard into the error.

## 5. Proving which machine a pasted transcript came from

When output contradicts the host you expect — a file "missing" that you know you created
there, or a service running that you never installed — do not argue about it. Compare state
only one host can hold: that service's status, a file only that host has, the OS edition.
A `Cannot find path` error means the file is absent *there*, not that the earlier write
failed somewhere else. Then ask for a single line of identity output rather than another
full paste.

## 6. Two mechanical traps in ops jobs

- **`gh workflow run <file> --ref <branch>` 404s unless the file exists on the default
  branch.** For a one-off ops job give the workflow a `push:` trigger bounded to the working
  branch and push to fire it; delete the branch afterwards so the job does not linger.
- **A multi-line script inside a YAML block scalar breaks when the script needs a column-0
  marker** (a shell/PowerShell heredoc terminator at column 0, or an escape sequence that
  the YAML layer interprets). Keep the payload on one line — encode it, ship it inside the
  job, decode and run it there — and validate the file with `yaml.safe_load` before pushing,
  because an invalid workflow fails as "no runs" rather than as an error.

Never pass a secret as a dispatch input on a public repo: inputs are visible in run
metadata. Public keys belong in a repo variable; anything else belongs on the machine.
