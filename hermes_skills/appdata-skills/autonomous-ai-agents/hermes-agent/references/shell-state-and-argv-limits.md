# Shell-state snapshots and the Windows command-line cap

A single symptom, identical on every command in one chat:

```
/usr/bin/bash: -c: line 77: syntax error: unexpected end of file from `if' command on line 76
```

while `bash -c 'echo hi'` works when you run it yourself. That difference is the whole clue:
the interpreter is fine, the string the tool hands it is not.

## Mechanism

The terminal tool builds one `bash -c <script>` per call. With `terminal.persistent_shell: true`
(the default) it replays the session's accumulated shell state — exported variables, functions,
aliases — into that script. A long session accumulates a lot: measured 2,423 lines / 82,557 bytes
with 86 exported functions.

**Windows caps a CreateProcess command line at 32,767 characters.** The script arrives truncated
mid-construct, so bash reports the last thing it was still waiting to close — usually an `if`.

The error is deterministic and the line number is stable across calls, which is why it reads like
a code bug rather than a size limit.

## Rule these out first (each is one command)

- **The interpreter.** `bash -c 'echo hi'` and `bash -l -c 'echo hi'` from Python — both 200-equivalent
  (rc 0). If those work, bash is not the problem.
- **The rc files.** `~/.bashrc`, `~/.bash_profile` are usually a couple of lines; run `bash -n <file>`
  on each. A malformed profile snippet is a real cause, just not this one.
- **The snapshot files on disk.** `$HERMES_HOME/cache/terminal/hermes-snap-*.sh` pass `bash -n`, and
  moving them aside changes nothing — the broken state is the LIVE session's environment, held in the
  gateway process. Deleting them is wasted effort.

## Fix

```bash
hermes config set terminal.persistent_shell false
```

That is `terminal.persistent_shell` in config.yaml. With it false, each command starts from the
login environment instead of replaying the accumulated snapshot, so the script stays small.

- **Trade-off:** exported variables no longer carry from one command to the next; the working
  directory still carries. For a long-lived agent session that is a good trade — a too-large
  snapshot breaks every command, while losing a stray `export` costs nothing.
- **It needs a gateway restart.** The value is read when the gateway starts, so a running process
  keeps replaying the old state until it reloads. Expect one restart before the fix is observable.
- Verify with a construct-carrying snippet after the restart: `if true; then echo ok; fi`.

## Why it matters beyond your own convenience

A cron job or subagent pinned to the `terminal` toolset produces **silent no-ops** when this bites:
the run records success, delivers nothing, and no failure counter moves. When auditing background
work, check whether a job's `enabled_toolsets` is exactly `["terminal"]` and whether its executions
actually emitted output — a clean failure rate is not evidence the job did anything.

## Do not generalise it

This is per-session state, not a broken tool. Other sessions, cron runs and fresh subagents build
their own small snapshots and work normally. Say "this session's shell state exceeded the Windows
command-line cap", never "the terminal tool does not work" — the second phrasing outlives the
condition and gets cited as a reason not to try.
