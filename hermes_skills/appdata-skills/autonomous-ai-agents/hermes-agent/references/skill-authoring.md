# Skill authoring with skill_manage

Constraints and mechanics of the skill library that bite when creating/editing skills.

## Description length is hard-capped at 60 chars

A skill `description` longer than 60 chars fails the whole skill_manage batch with a
rollback (the index clips longer text; the write is refused before anything lands).
Keep it one sentence, trigger first, ends with a period, and do not repeat the
category name. Move all detail into the skill body. Verify with an actual count —
a quick estimate is often wrong (e.g. a 141-char description rejected; a 66-char
one also rejected; 60 must be the hard ceiling).

## Rename = create + write_file, then delete separately

There is no rename op. To rename a skill: (1) `create` the new skill with the new
name (same category, full content), (2) `write_file` each supporting file (scripts/,
references/, templates/) into the new skill, (3) `delete` the old skill **as the
sole op in its own call** — delete does not compose with other ops and aborts the
whole batch when combined. The directory name does the alias work: renaming the
skill directory (e.g. `parallel-dispatch` -> `parallelize`) makes the catalog resolve
BOTH the declared name and the directory name, so `/parallel-dispatch` and
`/parallelize` invoke the same skill without duplicating content.

## Read-before-write is enforced

Patch or overwrite of an existing skill's SKILL.md / supporting file requires a fresh
`skill_view(name)` (or `skill_view(name, file_path=...)` for support files) in the
same review before the write. Content quoted earlier in a conversation does not
count. If a write is refused, load the target once and retry once.

## Batch atomicity

skill_manage operations apply atomically: one failing op rolls back every touched
skill. Put independent fixes in the same call only when none can fail; when a
change is risky, run it alone so a failure does not discard the rest.
