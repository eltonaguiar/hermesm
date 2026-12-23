# Editing a corpus `meta.json` without reflowing the file

A verdict bump must show up as a ~7-line diff, not 176. Corpus metas are `json.dumps(..., indent=1)` with **CRLF**
endings and insertion-ordered keys, and some files carry a trailing `\r\n`. So `indent=2` reflows the file and
`sort_keys=True` reorders it — both swamp the change and invite a conflict with a peer editing the same row. Two
more serialisation rules, both measured on a 7-file batch:

- Use `ensure_ascii=False`: these files carry literal UTF-8 characters (em dashes, arrows, emoji), not `\uXXXX`
escapes, and the default rewrites every one of them.
- Pass `sort_keys=True` only when the round-trip check below with `sort_keys=True` is byte-identical. Most files are
already alphabetically sorted so it is a no-op, but the unsorted ones get fully reordered (2 of 7 in one batch).
Without `sort_keys`, `json.load` preserves the file's own insertion order and the diff stays limited to the fields you
changed.

- **Do not patch the JSON with a line regex.** `^ "key": [^\r\n]*` stops at the first comma *inside* the value: real
  `verdict_note` strings contain commas and escaped quotes, so the substitution truncates the string and the file stops
  parsing (`Expecting ',' delimiter`). Measured on `algorithm-competition-refresh`.
- **Round-trip first, then edit.** Load the meta, assert
  `(json.dumps(m, indent=1, ensure_ascii=False) + '\n').replace('\n','\r\n') == raw` (try with and without
  `sort_keys`), then mutate the dict and serialise with the same options. The assertion tells you the file's own
  style instead of guessing; when it fails, diff the first differing character (one meta differed only by carrying
  a trailing CRLF).
- Write review `.md` files with an explicit `newline='\n'`.

## `--repo-dir` takes the owner/repo subdir, not the corpus root

This corpus nests one repo under `<corpus>/<owner>/<repo>/`, so the build is
`tools/build_index.py --repo-dir <corpus>/<owner>/<repo>`.
Passing the corpus root exits 1 with `has no WORKFLOWS/ directory`; passing it by mistake and then
"fixing" it by hand-writing `INDEX.json` beside the real one is the failure that message exists to prevent.

## When origin/main moves under you mid-tick

The corpus is shared and peers force-push. Sequence that survives it:

1. Save your new review documents out of the tree first (`shutil.copyfile` to scratch) — `git reset --hard` would
   delete untracked files you cannot regenerate cheaply.
2. `git checkout -B <branch> origin/main`, then **re-apply** the edits onto the fresh tree rather than rebasing history:
   re-read each `meta.json` verdict from the new tree first (a peer may have changed the row), write the reviews again,
   then re-run every generator and gate on this tree.
3. Commit, `fetch`, rebase, push, and prove the push by contents-API read-back of one `meta.json`, one review doc and
   `INDEX.json` — never by `rev-parse HEAD == rev-parse origin/main`.

## A pre-existing red gate: prove it on an untouched worktree

`check_dark_workflows.py` exiting 1 with `dark: N` is not necessarily yours. Before reporting or suppressing it, run the
same tool in `git worktree add --detach <dir> origin/main` and compare the JSON: identical `dark` and rc means the red
predates the tick. Say so explicitly in the report, naming the tree's HEAD sha.
