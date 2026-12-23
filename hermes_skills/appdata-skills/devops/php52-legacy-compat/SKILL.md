---
name: php52-legacy-compat
description: Use when editing PHP that runs on a PHP 5.2 shared host.
version: 1.0.0
author: Hermes Agent
license: MIT
metadata:
  hermes:
    tags: [php, php52, legacy, shared-hosting, lint]
    category: devops
    related_skills: [shared-hosting-remediation, gha-review-corpus, findtorontoevents-push]
---

# PHP 5.2 on a shared host — porting and guarding

## When to Use

Load this whenever the work touches PHP published to a PHP 5.2 host, or a live endpoint returns a PHP error page:
porting a `.php` file under a deployed API directory, adding a PHP syntax gate or linter, or diagnosing "endpoint
answers, but the body is garbage" on 50webs. Load it *before* writing any count of legacy constructs — a grep
count here is wrong by roughly 5x and mis-scopes the whole fix.

A shared host running PHP 5.2.17 (50webs here, `X-Powered-By: PHP/5.2.17`) turns any single 5.3+/5.4+
construct into a **whole-file parse error**. The file never runs, the endpoint answers HTTP **200** with an
error page in the body, and the surface looks "down" rather than "broken". Everything below exists to stop
that from being diagnosed as an outage or "insufficient evidence".

Conversion table and the full rule list: `references/construct-matrix.md`.

**The gated lint is `tools/php52_compat_lint.py`, and it now has a `short-ternary` rule** (merged in
PR #2265, 2026-12-14): `\?(?!\?|->)\s*:` flagged as 5.3, with the `(?!\?|->)` lookahead leaving `??`
and `?->` to their own rules. Before that fix the rule set had no shorthand-ternary check and a PR adding
`($a ?: $b)` passed green — when a gate's rule list looks incomplete, measure it against a two-line
fixture rather than trusting the badge. `tools/php52_lint.py` also has a `short-ternary` rule but no
workflow references it; do not confuse the two tools.
Live check that costs nothing: `OPTIONS` on the endpoint (it exits before the DB call) — a 200 with
`Access-Control-Allow-Methods` means the file still parses on 5.2.

## 1. Establish the deployed surface before touching anything

Only what the deploy actually uploads to the 5.2 host matters. Read the FTP/deploy workflows and collect the
paths they publish — do not convert the whole tree.

```bash
git ls-tree -r --name-only origin/main -- .github/workflows | grep -E '\.ya?ml$'
# then per file, find the upload targets:
#   lftp / ftp.storbinary / curl -T  -> the directory or file it sends
```

Directories that are *archived* in the repo (`reports/<something>_archive/…`), or Next.js build output, are not
deployed and converting them is wasted risk. When a directory is published wholesale but only some scripts run
under 5.2, confirm per file against the workflow that publishes it rather than assuming the directory implies it.

## 2. Scan with a comment- and string-aware linter, never with grep

```bash
python tools/php52_lint.py <deployed-dir> ...    # this repo: exit 0 clean / 1 findings / 2 usage
python -m pytest tests/test_php52_lint.py -q     # the linter's own regression tests
```

If the repo has no scanner, write one before writing fixes — the grep counts are wrong by a factor of five and
the fixes get scoped off them. Rules the scanner must implement are in the reference; the two that decide
whether its output can be trusted at all:

- **Blank string bodies but preserve their newlines.** Replacing a multi-line string with spaces collapses it and
  every later finding's line number drifts — you then "fix" harmless lines. `re.sub(r'[^\n]', ' ', body)`.
- **Short ternary is `\?\s*:`.** `\?[^:]?:` also matches a legitimate `$x ? 1 : 0`, so the report fills with
  false positives and the real ones hide.

## 3. Convert with evaluation safety, not text substitution

- `X ?: Y` → hoist `X` into a variable, then `($v ? $v : Y)`. Hoisting keeps a `getenv()`/`json_decode()` call
  evaluated once; an inline `(X ? X : Y)` evaluates it twice.
- `http_response_code(N)` → `header('HTTP/1.1 N <Reason Phrase>', true, N)`. Pick the real reason phrase and check
  the site is not after output has started.
- `__DIR__` → `dirname(__FILE__)`. `__DIR__/x.php` is *also* missing its concatenation dot — fix the path, not just
  the constant.
- `[]` → `array()`; `??` → an `isset()` ternary, but re-read the right-hand side first: if it calls a function or
  indexes something that warns, the naive rewrite changes behaviour.
- closures with `use (...)` → a named function or an inline loop.

When a value lives inside an array literal, insert the hoisted lines *before* the literal and replace the entry with
`'key' => $var,`. **Verify both halves of that two-part edit.** The replace can succeed while the insert misses
(indentation differs by a space), leaving an undefined variable — assert the definition's offset is before the use.

## 4. Verify on the deployed host, not just locally

A parse error page returns **200**, so status code is not evidence. Assert the body:

```bash
curl -s -o /tmp/b -w '%{http_code} ' 'https://<host>/<path>?action=status'; head -c 120 /tmp/b
# good: 200 {"ok":true,...}      bad: 200 "Parse error: syntax error, unexpected ..."
```

Failures announce themselves as `Parse error`, `Fatal error: Call to undefined function`, or
`Warning: Unexpected character in input: '\' (ASCII=92) state=1` — that last one means a generated file has
**literal `\n`** in it, i.e. the defect is in whatever writes the file (often a heredoc in the deploy workflow),
not in the PHP source you are reading. Fix the generator.

Report the split honestly: what now runs, and what remains — a file that still uses `??` 160 times needs a
rewrite, not a patch, and saying so is better than a half-converted file that parses but behaves differently.

## Pitfalls

- **Do not grade the surface by HTTP status.** Every one of these defects answers 200. Parse the body.
- **A fix that removes one construct can leave the file broken on another.** `http_response_code` on the DB-failure
  path is exactly the branch that runs when everything else is down — grep the whole file for the next construct
  after fixing one.
- **Do not mass-convert archives or build output.** Converting un-deployed trees produces a large diff nobody can
  verify and hides the real change.
- **The linter's own bugs are the ones that cost hours.** Both rules in §2 were learned by publishing a wrong
  count first; when a scan result surprises you, test the scanner against a two-line fixture before believing it.
- **`php -l` may not exist on the authoring host.** Do not block on it — the repo's PHP gate workflow is the parse
  check; say which gate covers it instead of claiming local verification you did not do.
