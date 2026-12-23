# PHP 5.2 construct matrix, and the rules a scanner must implement

## What breaks, and the 5.2-safe replacement

| construct | since | 5.2-safe form | notes |
|---|---|---|---|
| `$x ?: $y` short ternary | 5.3 | hoist `$x`, then `($v ? $v : $y)` | hoisting avoids double evaluation of a call |
| `$a ?? $b` null coalesce | 7.0 | `isset($a) ? $a : $b` | if `$b` calls or indexes, read the branch before rewriting |
| `[1, 2]` array literal | 5.4 | `array(1, 2)` | also `$x[] = …` is fine — that is append, not a literal |
| `function () use ($v) {}` | 5.3 | named function, or inline loop | closures appear where a callback was convenient |
| `http_response_code($n)` | 5.4 | `header('HTTP/1.1 $n <Reason>', true, $n)` | 200 OK, 400 Bad Request, 401 Unauthorized, 403 Forbidden, 404 Not Found, 409 Conflict, 422 Unprocessable Entity, 429 Too Many Requests, 500 Internal Server Error, 503 Service Unavailable |
| `__DIR__` | 5.3 | `dirname(__FILE__)` | `__DIR__/x.php` is additionally missing the `.` |
| `::class` | 5.5 | the class name as a string | |
| `finally` | 5.5 | duplicate the cleanup on both paths | |
| `namespace` / `trait` / `goto` | 5.3 / 5.4 / 5.3 | remove, or rename with prefixes | |
| `<?=` | needs `short_open_tag` on 5.2 | `<?php echo` | depends on host config, not the version alone |

Not a problem despite looking like one: `(?:...)` non-capturing groups and `https?:` inside a regex **string**.
Those are the words that make a naive count wrong.

## Scanner rules

Each rule is a regex applied to code with comments and string **bodies** blanked (quotes retained, newlines
preserved). Line numbers come from counting `\n` up to the match offset in the blanked text.

```
short-ternary         \?(?!\?)\s*:                 # NOT \?[^:]?:  (that matches $x ? 1 : 0)
null-coalesce         \?\?
short-array           (?:=|\breturn|\(|,)\s*\[     # '=' and 'return' and ',' before '[', not any '['
closure-use           function\s*\([^)]*\)\s*use\s*\(
class-constant        ::class\b
finally               \bfinally\s*\{
http-response-code    \bhttp_response_code\s*\(
dir-magic             __DIR__
```

## Stripping that keeps offsets intact

- block comment `/* … */` → spaces, newlines kept
- line comment `//`, `#` → spaces up to (not including) the newline
- `'…'` / `"…"` → quote + spaces-for-every-char-except-`\n` + quote; skip `\X` escapes; a multi-line string must keep
  its newlines or every later line number is wrong
- heredoc/nowdoc `<<<ID … ID` → spaces, newlines kept

## Interpreting the numbers

A scanner reporting the same construct in a file whose visible lines clearly do not contain it means the
stripper is broken, not that the file is. Check in this order: line-number drift (multi-line strings),
over-broad rule, then the file itself. Two-line fixture, assert the line, then trust the sweep.

Separate the counts by directory that actually deploys. One measured estate: 263 findings across the
deployed API trees, of which 165 were `??` in a single PHP-7-shaped proxy — a rewrite, not a patch — and the
genuinely mechanical remainder was 19 `http_response_code` calls and 5 `__DIR__` uses.
