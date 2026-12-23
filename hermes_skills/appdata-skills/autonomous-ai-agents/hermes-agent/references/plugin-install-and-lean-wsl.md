# Installing a Hermes plugin and validating it (Lean 4 proof plugins via WSL)

Use when the user asks to install a marketplace plugin (e.g. Proof Finder) and
"validate" it, especially when the plugin needs an external toolchain.

## Install / enable / validate

```bash
hermes plugins install <name-or-git-url>   # installs to $HERMES_HOME/plugins/<name>
hermes plugins enable <name>               # resolves Python deps; gateway reloads plugins
hermes plugins validate "<abs path to plugin dir>"
```

- `install` does not enable; `enable` is a separate step and prints which parts
  are active now vs deferred to the next session.
- `validate` is the pre-enable gate: read its output (tool collisions, security
  scan, private-core-import warnings). Warnings about `hermes_cli.*` imports are
  advisory; "Validation passed." is the verdict line.
- `hermes plugins list` confirms status/version afterwards.
- Read the plugin's `plugin.yaml` / `README.md` for its execution mode instead
  of guessing. Proof Finder, for example, runs Lean `local` on Linux/macOS and
  through **WSL on Windows** (`mode: auto`), with no SSH/remote mode: a Linux
  box like gx10 cannot host its Lean checks unless Hermes itself runs there.

## Lean 4 toolchain in WSL (Windows)

```bash
# inside the WSL distro
curl -sSfL https://raw.githubusercontent.com/leanprover/elan/master/elan-init.sh -o /tmp/elan-init.sh
sh /tmp/elan-init.sh -y --default-toolchain leanprover/lean4:v4.35.0
sudo apt-get install -y ripgrep bubblewrap
```

- Use the plugin's own default toolchain (`_DEFAULT_LEAN_TOOLCHAIN` in its
  `runner.py`) so `lean-toolchain` files match.
- Validate a Lean file WITHOUT a lake project: `lake env lean Main.lean`
  (exit 0 = typechecked). `lake build` fails with "no configuration file" when
  there is no `lakefile.lean`/`lakefile.toml`; do not write a lakefile just to
  smoke-test the toolchain.
- Mathlib setup is the plugin's own "Setup Mathlib" action and downloads a lot;
  do not pull Mathlib just to validate that Lean runs.

## Pitfall: `$` in a WSL command is expanded twice

`wsl.exe -d Ubuntu -- bash -lc '...$HOME...'` from Hermes's bash can arrive with
`$HOME`, `$PATH`, `$?` already expanded (once by the outer shell, once inside),
producing `syntax error near unexpected token '('` from unquoted `Program Files (x86)`
in an expanded PATH. Write the script to a file and run it directly:

```bash
# pf_setup.sh lives on the Windows side; WSL reads it through /mnt/c
wsl.exe -d Ubuntu -- bash /mnt/c/Users/<user>/diag/pf_setup.sh
```

No `-lc`, no outer `$` expansion. Also print `whoami`/`$HOME` in the script: the
invocation may run as root, in which case `~/.elan` means `/root/.elan` and the
plugin's WSL user must match.
