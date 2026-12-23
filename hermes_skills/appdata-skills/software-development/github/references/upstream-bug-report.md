# Reporting a defect upstream with measured evidence

Use when filing or following up on a bug report against a vendor/maintainer of a tool you run
locally (router, daemon, SDK) — the goal is a thread the maintainer can act on, not a play-by-play.

## Shape of a report that gets fixed

1. **One issue, few comments.** Post one complete report, then *edit* it as facts change. If a
   second comment is unavoidable (new measurement, correction), it is a consolidation, not a
   reaction — see "Consolidate" below. A comment per finding reads as noise and buries the ask.
2. **Lead with mechanism, then repro, then impact.** The maintainer wants the code path
   (`file.ts :: functionName`, the constant that governs it), a command a stranger can run, and
   what it costs the user in rows/requests/dollars. Diagnosis before diplomacy.
3. **Numbers come from the system's own store, not the UI.** Query the product's database/logs and
   state the query. "1,556 active rows, all written within 2 minutes, 333 on one key" is an argument;
   "it feels broken" is not. Include the version/build you measured (`ProductVersion`, sha256 of the
   archive) so the fix can be tied to a build.
4. **Before/after table.** One row per measure, old build vs new. This is the single most persuasive
   artifact in the whole thread and it survives being skimmed.
5. **Say what you already did locally, and whether it is a fix or a workaround.** Maintainers discount
   reports from people who patched around the bug; naming your patch buys credibility and lets them
   see which asks still matter.
6. **Fixability split.** A short table: gap → fixed by us / needs vendor / both, with one clause of
   why. It converts a wish list into a triage, and it is what turns "nice suggestions" into
   "these five items, one of which only you can do".
7. **Rank the asks by silent failure.** Anything that degrades the product over weeks with no error a
   user would notice outranks a loud failure of the same severity.
8. **End by asking which items are already planned**, so you can drop them and only report the rest.
   Also ask which one they would prioritise; it invites a reply instead of a shrug.
9. **No secrets, ever.** No tokens, keys, hostnames with credentials, or JSON spelling of a key
   anywhere in the body — including inside pasted command output and SQL.

## Consolidate, then retract

- When several findings accumulate, post **one** consolidated comment: what the fix did (measured),
  what you retired on your side, the ranked gaps with evidence, and a closing line saying none of it
  blocks you. That comment is the record; earlier replies become history.
- **Retract your own wrong claims explicitly, in public.** "Everything above stands except one line,
  and it is mine to fix because it came from me" — then the corrected table. Quietly revising is
  worse than being wrong once.
- **Re-verify a peer's or your own earlier claim before repeating it.** A retraction is also a claim:
  in one thread a peer's "both spellings resolve now" retraction was itself false because the second
  spelling was disabled, not resolvable. Re-probe both sides and publish the narrower true statement
  rather than the tidy one.
- Do not close the issue yourself after asking questions. Leave it open for triage, and say you are
  available to test a build.

## Answering replies: validate first, then correct yourself in public

A reply on your thread is a claim to check before it is a person to thank. The order is always:
read the code path, then write the answer.

- **When a peer or maintainer contradicts you, open the file and read the line before replying.**
  Measured case: a maintainer said our reported "403 becomes `success: true`" was impossible; the
  module did `response.raise_for_status()` and only retried on `>= 500`, so they were right and the
  pasted success came from a 2xx. Grep the function, quote the line, concede.
- **Correct the artifact, not just the comment.** If the title/body carries the wrong claim, `PATCH`
  the issue: new title for the narrower true defect, and a blockquote correction at the TOP of the
  body saying what was withdrawn and why. A correction buried in comment #7 leaves a wrong claim live
  for everyone who reads the top — that is the failure mode, not the original mistake.
- **Thanking is not the reply.** "Thanks!" on a technical thread wastes the turn. Each reply should
  add one of: a confirmation with the evidence that settles it (`server/index.ts:4187 has the route,
  so my URL was wrong`), the one defect that remains real, or the scope you will hold a volunteer to.
- **For a volunteer offering to fix, answer with scope boundaries and acceptance criteria**, not
  encouragement: what is in scope, what is deliberately out of scope (and why a wider change is a
  different PR), the tests you want (one per failure shape, the exit code asserted, before/after log
  line), and an offer to re-run the repro on their branch. That is the difference between a
  collaborator and a spectator.
- **When a maintainer salvages your patch into their own PR, concede the specific point they were
  right about and say why your version was unsafe** (e.g. a revision-keyed memo that would hand one
  tenant's data to another in a multiplexed process). Then explain why the part they kept is safe,
  so the reviewer can check the reasoning rather than the credit.

## Mechanics that save a round trip

- Write the body to a file, post with `gh issue comment <n> --repo <owner>/<repo> --body-file <path>`;
  never inline a long body in a shell string (backticks, parentheses and `!` get mangled).
- Commit the exact text to the working repo (`docs/issue_<n>_*.md`) so the report is versioned beside
  the measurements it cites, and so a later session can see what was already said.
- Verify the post: `gh issue view <n> --json comments,state` and assert the last comment's length,
  author and timestamp — plus a regex for anything key-shaped. A `rc=0` from `gh` is not proof the
  body rendered as intended.
- Expect a linter/parser to reject long bodies with unescaped `|` inside tables; escape them.
