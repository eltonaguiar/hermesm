# Porting Hermes skills to another agent runtime

How to make a Hermes custom skill (e.g. `/parallel-dispatch`, `/worthlesspieceofshitbrowser`) available in a *different* agent app that has its own skill system — OpenMausBot / "MausBot" is the reference case, but the shape applies to any runtime that reads `~/.agents/skills`.

## Format parity (why it is mostly a copy)

Both sides use the **same skill format**: a directory with `SKILL.md` whose YAML frontmatter carries `name:` and `description:`, plus optional `references/`, `scripts/`, `assets/` subfolders. Port the **whole directory**, not just `SKILL.md` — the scripts and references are load-bearing.

| | Hermes | OpenMausBot / agents |
|---|---|---|
| Skills root | `$HERMES_HOME/skills` (nested under category folders + some at root) | `~/.agents/skills` (Windows: `C:\Users\<user>\.agents\skills`) — **flat** |
| Discovered by | index keyed on frontmatter | global auto-scan of `~/.agents/skills/<name>/SKILL.md` |
| Per-bot extra links | — | `.openmausbot/skill-state/<bot-id>/managed-links.json` (JSON array) and `task-links/<thread>.json` |
| Manager-owned marker | — | a `.browserclaw-managed.json` (`{skillName, contentHash}`) inside the skill dir means an external manager owns it |

## The one mapping rule: target folder = frontmatter `name:`

The `/slash-command` comes from the frontmatter `name:`, **not** the Hermes folder name — they can differ. Flatten each skill to `~/.agents/skills/<frontmatter-name>/`. Example: `autonomous-ai-agents/parallelize/SKILL.md` with `name: parallel-dispatch` must land at `~/.agents/skills/parallel-dispatch/` to become `/parallel-dispatch`. Resolve the name by regexing the first lines of each `SKILL.md` (`^name:\s*(\S+)`), do not trust the directory name.

## Two move strategies

- **Junction** (recommended — single source of truth, edits in Hermes propagate):
  `cmd /c mklink /J "<dst>" "<src>"`. No admin needed on the same volume. Breaks if the Hermes source dir is moved/renamed. **Do not junction a manager-owned skill** (one with `.browserclaw-managed.json`) — its manager tracks a contentHash and fights a moving target; copy those instead.
- **Copy** (`shutil.copytree`): independent snapshot. Use when the target should be frozen, or the skill is manager-owned.

## Batch procedure

1. Walk `$HERMES_HOME/skills`, collect `(frontmatter-name, dir)` for every `SKILL.md`.
2. For each selected skill: target = `~/.agents/skills/<name>`; skip if it already exists (report as skip, do not overwrite).
3. Junction or copy (whole dir).
4. Restart/refresh the target app so it re-scans. If a specific bot still does not list it, add the skill's path to that bot's `managed-links.json` array.
5. Verify by asking the bot to list skills and invoking the `/slash-command`.

Start with a **curated set** (the ones actually wanted), confirm they resolve in the target app, then bulk the rest. Do not blindly `--all`: many Hermes skills are runtime-specific (memory internals, plugin-provided skill families) and mean nothing in another runtime.

A dry-run-first porter script is trivial to write: scan + regex the name, print the plan, then `--apply` to junction/copy, skipping existing targets. Default it to dry-run.

## A name that already exists in the source tree blocks `skill_manage create`

`skill_manage(action='create')` searches **every** skill root on the search path, so writing a
native replacement for a skill that still lives in `$HERMES_HOME/skills` is refused —
"a skill named X already exists at <hermes path>" — and the whole operation batch rolls back.
When the ported skill must keep the same command name (a rewrite, not a copy), write the
directory yourself: `os.makedirs(target, exist_ok=True)` plus a `SKILL.md` starting with the
two-line frontmatter (`name:`, `description:`). Nothing else is needed for discovery; the
file is simply unmanaged afterwards, so say that when you report.

## What not to port

| Kind | Examples | Why it means nothing in the target |
|---|---|---|
| Hermes-runtime control | gateway supervision, model-list refresh, update/repair, cron venv, tab-chat dispatch, log-path publishing, kanban board | they start, repair or read Hermes' own processes and paths; the target has no such process |
| Test artifacts | `coms_test`, `minimal-test`, `test-skill-create` | never meant to run |
| Foreign memory stores | `remember`/`recall`/`forget`/`session-history` | they write another product's memory DB; keep them only if the target really uses that store, otherwise they confuse which memory is which |

Keep browser/CDP, CI, trading, job-search and host-ops skills: their procedures and paths are
runtime-independent, and only the literal tool calls inside them need translating.

## Compatibility caveats (procedure ports, tool calls do not)

Hermes-written skills call **Hermes-only tools** — `execute_code`, `delegate_task`, `tool_call`/`tool_search`/`tool_describe`, `skill_view`, `memory`, and Hermes's bash/MSYS `terminal`. A different runtime (codex / opencode-style engines) exposes different tool names. The procedure, paths, and logic port cleanly; any literal tool invocation inside the skill body needs rewriting to the target engine's equivalent (shell, browser MCP, etc.). The `metadata.hermes.*` frontmatter block is harmless extra data in the target — keep it or strip it, it does not affect loading.
