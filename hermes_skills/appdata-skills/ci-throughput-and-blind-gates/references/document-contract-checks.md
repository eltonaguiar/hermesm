# Document-contract checks: make a doc prove itself against the code

When a document is the only place an outside agent learns an interface (how to file a card, a topic
to publish to, a field a parser requires, a cron id that exists), it WILL drift from the code that
actually implements it unless something compares them. A written-from-memory note about an interface
has the same failure shape as a blind gate: a paragraph someone trusts that names things that do not
exist. Fix by building a check that extracts every concrete artifact the doc cites and asserts each
against the source of truth.

## Workflow

1. **Enumerate the artifact types the document cites.** Typically: topics (MQTT subscriptions), field
   names, cron ids, CLI flags, endpoint paths. Each type has a different source of truth: the
   subscriber script's `TOPIC` constant, a `REQUIRED` tuple, the live cron `jobs.json`, an argparse
   parser.
2. **Extract all cited artifacts from the doc text** (regex per type). Collect into sets so the check
   reports the count of each type ("N topics, M fields, K cron ids verified").
3. **Assert each against the real source.** For MQTT topics: the cited topic must equal the actual
   subscription or be under its wildcard prefix (an `#`-terminated subscription covers every topic with
   that static prefix). For cron ids: must exist in the live cron list. For fields: must be read by
   the code the doc names.
4. **Inverted checks for negative claims.** When a doc says "X is NOT read by anything" (a corrected
   claim), the assertion flips: fail if X IS present in the source.
5. **Plant-failure tests in both directions** (this is the part that makes it a check, not a log):
   - a clean doc passes;
   - a planted wrong topic fails, naming the doc line number;
   - a removed/renamed cron id fails;
   - the check runs in under two seconds (daily suite budget).
6. **Name the generator in the document itself** so a reader knows the facts below are re-verified on
   every run, not remembered. A doc that says "this note is checked by tools/check_...py" converts a
   trust-me paragraph into a re-runnable claim.

## Pitfalls

- **Regex over-collection.** A broad pattern like `(?:tasks|inbox)/...` matches filesystem paths
  (`inbox/processed/`) as if they were MQTT topics. Scope the pattern to the actual topic namespace
  (e.g. only `tasks/...`), and treat non-topic path tokens as route-B/route-C filesystem paths, not
  topics.
- **Template placeholders truncate the match.** A pattern `tasks/inbox/<requester>/<anything>` stops at
  `<`, producing a partial token. Do not strip the trailing `/` after extraction: stripping turns `t/`
  into a bare token that fails a prefix check. Accept any token that starts with the subscription's
  static prefix, including the template itself.
- **Bare-vs-wildcard comparison.** The subscription is `tasks/inbox/#`; a cited `tasks/inbox` is NOT
  under `tasks/inbox/` (missing slash) but `tasks/inbox/` IS. Compare against the wildcard prefix
  rather than string equality of the whole topic.
- **A check with no planted-failure test proves nothing.** If you never observe it fail on a planted
  wrong citation, you have a script that prints OK, not a contract gate.

What this protects against: an interface note written from memory (fictional route C), a removed cron id
that the doc still tells people to rely on, and a field the parser no longer reads.
