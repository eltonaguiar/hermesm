# Verifying what a task card says exists

A card body is read as evidence by every downstream worker. It can cite paths, byte sizes, hash prefixes and
run output. None of that is checked by anything unless you check it. This is the design that works, and the
classifications that keep it from crying wolf.

## What to extract from a body

- **Paths**: `(?:docs|tools|tests|data|config|<pkg>)/[\w./-]+\.(?:json|md|py|html|csv|patch|txt|js)` — one regex
  over the body text is enough; bodies rarely cite a path in a form a human would parse differently.
- **Byte sizes**: `path (12,345 B)` next to the path it belongs to.
- **Hashes**: `sha256[:=] <hex>` or a short prefix; keep the length used, a 12-char prefix is the common cite.
- **Run claims**: `rc=0`, `exit 0`, `N passed`, `MISSING 0` — these cannot be re-derived from the filesystem, so
  label them "unverifiable here" rather than passing them.

## Classifications (this is what stops false alarms)

| Status | Meaning | Fails the run? |
|---|---|---|
| `held` | path present, cited size and hash (if any) agree | no |
| `changed_since` | path present, cited bytes or hash moved | **no** — files change after a card is written; report it as drift |
| `other_repo` | not in this tree, but found in another checkout on the machine | no |
| `outside_repo` | cited but not expected in any tree (workspace, URL, absolute path) | no |
| `missing` | cited, expected in-repo, absent from every candidate tree | **yes** (non-zero exit) |
| `no_claims` | body cites no paths at all | no |

Only `missing` is a broken claim. Folding drift, shims and other-repo hits into the failure bucket produces a
tool whose output is mostly noise, and a noisy audit gets ignored — the same fate as a check that is red by
construction.

## Skeleton

```python
PATH_RE = re.compile(r"\b((?:docs|tools|tests|data|config)/[\w./-]+\.(?:json|md|py|html|csv|patch|txt))\b")
SIZE_RE = re.compile(r"([\w./-]+\.(?:json|md|py))\s*\((\d[\d,]*)\s*B")
SHA_RE  = re.compile(r"sha\s*(?:256)?\s*[:=]?\s*([0-9a-f]{8,64})", re.I)

for card in done_cards(limit):
    body = body_of(card)                      # kanban show <id>, slice from 'Body:'
    for path in PATH_RE.findall(body):
        full = os.path.join(ROOT, path)
        if not os.path.exists(full):
            hit = first_existing(path, OTHER_REPOS)      # other checkouts on this machine
            record("other_repo" if hit else "missing" if in_repo_scope(path) else "outside_repo")
            continue
        if cited_size and os.path.getsize(full) != cited_size: record("changed_since"); continue
        if cited_sha and not sha256(full).startswith(cited_sha): record("changed_since"); continue
        record("held")
```

## Two lookups that matter

- **Search other checkouts before calling a path missing.** Cards legitimately cite files from a sibling repo.
  Include: the other local clones, and any sparse/shallow clone you keep for cross-repo work. Without this the
  first sweep reported every foreign path as a broken claim.
- **Normalise before comparing hashes.** A CRLF/LF difference is not a code difference; hash the bytes with
  `\r\n` collapsed to `\n`. A deployed script that merely re-wraps its source is `held`, not `stale`.

## Limits to state in the artifact

1. **Post-hoc blindness.** If the cited file was created after the card, the verifier sees it and passes. Absence
   is only observable at the moment it exists — record it then, in your own artifact.
2. **No verb detection.** "I wrote X" and "I read X" are the same path in a body. Adding verb proximity
   (`wrote|created|built` vs `read|cited|from`) narrows it but never removes the ambiguity; a bare path is a
   citation, not a claim of authorship.
3. **Workspaces are elsewhere.** A cited artifact often lives in the task's workspace directory or an agent
   scratch path. Not finding it in the repo is a question ("where does this live?") before it is an accusation.

## What to do with a `missing` claim

Do not silently rebuild it and mark the card done. Record the absence plus what you built instead, name the
cards affected, and open a card to recover or retire each citation (search workspaces, commit what is found,
mark the rest unsupported). A citation a reader cannot open is the same as no evidence, and rebuilding it
quietly destroys the only trace that anything was wrong.
