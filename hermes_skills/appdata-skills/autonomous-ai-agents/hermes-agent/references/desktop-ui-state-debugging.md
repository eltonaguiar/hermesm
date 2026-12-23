# Desktop UI: "the setting doesn't apply" / a row looks wrong

Use when the operator reports that something in the Hermes desktop app has no visible effect
(a color pick, a toggle, a rename, a badge) or that a sidebar/tab state looks wrong.

## Procedure

1. **Find the feature in desktop source.** Source root:
   `$HERMES_HOME/hermes-agent/apps/desktop/src` (git checkout, so it is the real UI, not a bundle).
   Start from the label the operator saw: grep it in `src/i18n/en.ts` (or `components/`), then grep the
   component name across `src` to collect every writer AND every reader. A menu item and the thing it
   changes usually live in different directories (`app/chat/sidebar/…` vs `store/…`).

2. **Check what the app actually persisted before touching code.** Desktop-local settings are
   `persistentAtom('hermes.desktop.<key>', …)` (`src/lib/persisted`), i.e. Chromium localStorage:

   - Windows location: `%APPDATA%\Hermes\Local Storage\leveldb\` (`*.log`, `*.ldb`).
   - Binary-safe grep for the key: `grep -a -o 'hermes.desktop.<key>' <leveldb dir>/*`.
   - Read the value with Python: find the key bytes in the file, then find the next `{`, scan balanced
     braces, `json.loads` the slice. Values are plain UTF-8 JSON after a one-byte encoding prefix — do
     not try to decode the region as UTF-16; that yields mojibake.

   A value present here proves the write path works. Then the defect is in resolve/render, not input.

3. **Trace the reader and note where it can render.** For per-row state there are usually two sidebar
   implementations plus pane tabs; check all of them, and check what the row object they pass contains.

4. **Confirm visually, non-destructively.** `computer_use` action=`capture`, `app="Hermes Agent"`
   (window title is `Hermes`), mode=`vision`; crop the sidebar with `vision_analyze` `region` when the
   marks are a few pixels. Rows that DO show the effect (and rows that do not) are the strongest
   evidence \u2014 compare them against the stored values.

5. **Report state, not speculation**: which key holds the value, what is stored, which condition gates
   the render, and what the operator can do about it.

## Pitfalls

- **"It does not apply" is often a visibility problem, not a persistence problem.** Before calling it a
  bug, check the render condition. Session color paints ONLY the leading status dot (about 5px,
  `--portal-sidebar-dot`) and ONLY in the `idle` dot state; `working`, `unread`, `needs-input` and
  `stalled` draw their own glyph and discard the user color (`store/session-color.ts`,
  `app/chat/session-status-dot.tsx`, `app/chat/sidebar/portal/portal-live-mark.tsx`). A chat that is
  actively working therefore never shows the picked color.
- **Writer and reader must key on the same id.** The session-color picker writes
  `sessionPinId(session)` \u2014 the durable lineage root \u2014 but only after finding the row in `$sessions`;
  when the row lives in another slice (messaging chans, project tree) it falls back to the RAW session
  id, while every reader resolves `sessionPinId`. An override stored under a raw id never matches a
  compressed session. Verify the lineage before declaring a mismatch: in `$HERMES_HOME/state.db`,
  `sessions.parent_session_id` NULL means `_lineage_root_id` is NULL and `sessionPinId == id`, so a
  raw-id key is harmless for that row.
- **`local-<sha256>` ids are bound local session ids** (they show up as `chat_id` and in
  `conversation_generations.session_key`); they are not a separate namespace from `$sessionPinId`
  results, so do not treat them as aliases that need translating.
- **Use `ls`/glob on `C:/…` paths, not `find`** \u2014 root-recursive `find` is deny-ruled in this user's
  config and returns nothing useful.
- Useful companions: `$HERMES_HOME/state.db` (sessions/messages), and
  `persistence/sqlite/conversation/_store/sessions.py` for what the API actually returns
  (`_lineage_root_id` is non-null only when compression rotated the id).
