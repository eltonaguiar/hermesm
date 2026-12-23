# Code Presentation in EBOND Labs

Reusable patterns for presenting server-side scripts so the learner sees both the learning aid and the copy-paste production version, with syntax coloring that survives GitHub Pages + Rouge.

## Two-Version Pattern (collapsed + open)

Use this markup when the script is non-trivial:

```html
<details markdown="1">
<summary><strong>CODE WITH COMMENTS</strong> <em>(click to expand — fully annotated version)</em></summary>

```javascript
/* header block: PURPOSE, CRUD equivalence, how the call happens, BREADCRUMB, FLOW, per-line comments */
(function executeRule(current, previous) { … })(current, previous);
```
</details>

<details open markdown="1">
<summary><strong>CODE</strong> <em>(production-ready — see "CODE WITH COMMENTS" above for annotations)</em></summary>

```javascript
(function executeRule(current, previous) { … })(current, previous);
```
</details>
```

Rules:
- First block collapsed (`<summary>` only), second carries `open` so the production script is immediately visible.
- Both use `markdown="1"` or Kramdown emits the fences as literal text.
- The commented version always explains: the CRUD verb equivalence (PATCH = partial update, PUT = replace), the exact breadcrumb to the REST Message and its HTTP Methods child, why `setStringParameterNoEscape` matters (concrete example: a quote in the value would otherwise produce invalid JSON and `400`), and the path-substitution vs body-field distinction for `${snow_sys_id}`.
- Comment blocks must describe the code that follows. A `// Guard 1` label above no code is worse than no comment — rewriting a rule means rewriting its comments in the same commit.

## Layout: never a script inside a 3-column cell

A long `<pre>` in a narrow Details cell widens the whole page past the viewport. Put the code in its own full-width row of the same bordered table:

```html
<table style="border-collapse:collapse; width:100%; border:2px solid #333; table-layout:fixed;">
  <thead><tr>
    <th style="width:17%;">Step</th><th style="width:15%;">Action</th><th style="width:68%;">Details</th>
  </tr></thead>
  <tbody>
    <tr><td>…</td><td>…</td><td>The code is printed full-width in the next row.</td></tr>
    <tr><td colspan="3"> <!-- both <details> blocks here --> </td></tr>
  </tbody>
</table>
```

Plus, in `site/assets/css/style.css`: `td pre, td .highlight pre { max-width:100%; overflow-x:auto; }` and `td { overflow-wrap:anywhere; }` so only the block scrolls.

## Syntax Highlighting (Rouge CSS)

The `pre` background is dark in **both** themes (`--pre-bg:#0f1720` light, `#060a0e` dark), so ONE dark-friendly palette is correct. GitHub-light colours (dark-blue strings on a near-black block) are unreadable — that is what "I don't see any colour coding" means.

```css
.highlight .c, .highlight .c1, .highlight .cm, .highlight .cs { color:#9aa7b4; font-style:italic; } /* comments */
.highlight .k, .highlight .kc, .highlight .kd, .highlight .kn, .highlight .kp, .highlight .kr, .highlight .kt { color:#ff8a80; } /* keywords */
.highlight .s, .highlight .s1, .highlight .s2, .highlight .sx, .highlight .sb, .highlight .sc { color:#a5d6ff; } /* strings */
.highlight .mi, .highlight .mf, .highlight .mh, .highlight .mo { color:#79c0ff; } /* numbers */
.highlight .nf, .highlight .na, .highlight .nb, .highlight .nx { color:#d2a8ff; } /* functions, attributes, names */
.highlight .o, .highlight .ow { color:#ff8a80; } /* operators */
.highlight .nt { color:#7ee787; } /* html tags */
.highlight .p { color:#c9d1d9; } /* punctuation */
.highlight .err { color:#ffa198; }
```

No `[data-theme="dark"]` overrides are needed with this palette. Verify by measurement after deploy: `getComputedStyle` on `.highlight .cm` should be `rgb(154, 167, 180)` and italic, `.kd` `rgb(255, 138, 128)`, `.s1` `rgb(165, 214, 255)`. If every selector returns null, the `<details>` is missing `markdown="1"` and Rouge never ran — the block is plain text.

## When to Use the Two-Version Form

Apply when the script contains any of:
- A guard clause whose absence or presence changes behaviour (test the update event, not a data field — see `references/bidirectional-sync.md`).
- External-ID path substitution (`${snow_sys_id}`).
- Parameter escaping that would otherwise produce `INVALID_JSON`.
- A REST Message / HTTP Method the learner must locate by breadcrumb.

A one-line `gs.info('hello')` needs only the open block.
