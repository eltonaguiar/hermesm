# Same host, one step green and its sibling 530s — compare the INPUTS, don't add retries

Use when two steps in one job talk to the same FTP/SFTP/API host with different credential secrets and
only one of them works, or when a deploy is `530 Login authentication failed` while an independent probe
reports the same account logging in fine.

The instinct is to treat the 530 as flakiness and add a retry with a delay. That is the wrong tool: if the
step is sending a **different value** than the one that works, every attempt fails identically and the pause
only lengthens the red. Prove what the step actually sends before touching the retry logic.

## 1. Rule out the host and the protocol first (2 minutes)

```python
import socket
for port in (21, 990):
    try:
        s = socket.create_connection((host, port), timeout=10)
        banner = s.recv(80) if port == 21 else b''
        s.close(); print(port, "OPEN", banner[:60])
    except OSError as e:
        print(port, "FAIL", type(e).__name__)
```

- Port 990 **refused** + port 21 answering `Pure-FTPd [privsep] [TLS]` = no *implicit* FTPS, explicit only.
- **But a sibling step using the SAME action and the SAME `protocol:` and succeeding on the same host rules
the protocol out.** A 990 refusal only becomes the cause when nothing else on that host works with that mode.

## 2. Print the SHAPE of each secret, never its value

Per credential pair, emit facts that can explain a mangled login:

```bash
shape() {  # name user pass
  local name="$1" u="$2" p="$3"
  local uat=no; case "$u" in *@*) uat=yes;; esac
  local uws=no; case "$u" in " "*|*" "|*"	"*) uws=yes;; esac
  local pws=no; case "$p" in *" "*) pws=yes;; esac
  local ucase=alllower; [ "$u" != "${u,,}" ] && ucase=hasupper
  printf '%-30s user_len=%s has_at=%s user_ws=%s pass_len=%s pass_ws=%s user_case=%s\n' \
    "$name" "${#u}" "$uat" "$uws" "${#p}" "$pws" "$ucase"
}
shape "50WEBS creds"   "$U_50" "$P_50"
shape "TDOTEVENT creds" "$U_TE" "$P_TE"
```

And the host string, which is the input people forget:

```bash
hshape() {  # name host
  local name="$1" h="$2"
  local scheme=no slash=no colon=no space=no dot=no
  case "$h" in *"://"*) scheme=yes;; esac; case "$h" in */*) slash=yes;; esac
  case "$h" in *:*) colon=yes;; esac;      case "$h" in *" "*) space=yes;; esac
  case "$h" in *.*) dot=yes;; esac
  printf '%-30s host_len=%s has_scheme=%s has_slash=%s has_colon=%s has_space=%s has_dot=%s\n' \
    "$name" "${#h}" "$scheme" "$slash" "$colon" "$space" "$dot"
}
```

A scheme, trailing slash, port or space in a `server:` value is harmless to `lftp` (it parses) and fatal to an
action that composes its own connection string — so shape-check the host before theorising about auth.

## 3. Then prove IDENTITY, not shape

Shape can match while the values differ. Compare directly, printing only yes/no:

```bash
same() { [ "$1" = "$2" ] && echo yes || echo no; }
printf 'user_TE_eq_50=%s pass_TE_eq_50=%s host_TE_eq_50=%s host_TE_eq_MAIN=%s\n' \
  "$(same "$U_TE" "$U_50")" "$(same "$P_TE" "$P_50")" \
  "$(same "$H_TE" "$H_50")" "$(same "$H_TE" "$H_MAIN")"
```

## 4. Read the result as a diagnosis

| user | pass | host | conclusion |
|---|---|---|---|
| yes | yes | yes | the second step is a **duplicate deploy**: same account, same destination. Remove it (or keep one step); retries and pauses cannot help. |
| yes | **no** | yes | **stale password for a valid username** — the step logs in as an account whose working password the sibling step already has. Reuse the sibling's secret; a retry ladder is pure cost. |
| no | — | yes | two distinct accounts on one host; compare their docroots before assuming either is wrong. |
| — | — | **no** | different destinations: they are genuinely two deploys, and the host string itself is the suspect. |

Also check whether the failing step writes the **same `server-dir`** as the working one. Same host + same user +
same remote dir + different password is a copy of a deploy wearing the other step's stale secret.

## 5. Prove the fix without waiting for the next cron

- Re-run the probe with the corrected inputs and read the printed line, not the conclusion.
- `yaml.safe_load` the workflow and print `[s['name'] for s in job['steps']]` so a removed/added step is visible.
- Then let one real scheduled run confirm; if another agent edits the same workflow concurrently, **re-read the
  file from `origin/main` at diagnosis time** — a peer may already have replaced the ladder with the correct
  secret, and your patch would then be a duplicate of their fix.

## Pitfalls

- **A diagnostic workflow's green conclusion proves only that the probe script ran.** Cite its printed
  `OK login works` / `FAIL 530 auth` lines; an `lftp`-based probe and the deploy *action* are different
  connection stacks, so a probe login never proves the action will authenticate.
- **Do not add env keys to a step by first-match string replace.** A sibling step frequently carries an
  identical `env:` line (same secret set), so the replacement lands in the wrong step and the new keys are
  silently dropped or a duplicate `env:` shadow-cancels them. Locate the target step's own anchor line, then
  insert at the first `env:` **after that index**, and confirm with `yaml.safe_load(...)['jobs'][job]['steps'][i]['env']`.
- **Re-validate the embedded shell after any structural edit**: `bash -n` on the extracted body catches the
  unclosed `case`/function that YAML happily accepts.
- **Cut the worktree from a freshly fetched `origin/main`.** A patch anchor that "should exist" and doesn't is
  usually a stale base, not a typo — and here it also hides a peer's concurrent rewrite of the same step.
