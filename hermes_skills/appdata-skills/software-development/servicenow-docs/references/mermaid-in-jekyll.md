# Mermaid in this Jekyll repo — working setup & verification

## Why it needs setup at all

`jekyll-theme-minimal` ships no Mermaid pipeline. With no scripts, ```mermaid fences render as plain code. Add Mermaid.js without care and it renders an error bubble instead. Both failure modes look like "the diagrams are dead."

## Layout snippet (`_layouts/default.html`, before `</body>`)

```html
<script src="https://unpkg.com/mermaid@10.9.1/dist/mermaid.min.js?v=YYYYMMDD"></script>
<script>
  mermaid.initialize({ startOnLoad: false, theme: 'dark', securityLevel: 'loose' });
  document.addEventListener('DOMContentLoaded', function () {
    document.querySelectorAll('pre code, code').forEach(function (codeEl) {
      var text = codeEl.textContent.trim();
      if (/^(flowchart|graph|sequenceDiagram|classDiagram|stateDiagram|gantt|pie|mindmap|requirementDiagram|block-beta|C4Context|stateDiagram-v2)/.test(text)) {
        var preEl = codeEl.parentElement;
        var container = preEl && preEl.tagName === 'PRE' ? preEl : codeEl;
        var mermaidDiv = document.createElement('div');
        mermaidDiv.className = 'mermaid';
        mermaidDiv.textContent = text;
        container.parentNode.replaceChild(mermaidDiv, container);
      }
    });
    window.mermaid.init(undefined, undefined, document.querySelectorAll('.mermaid'));
  });
</script>
```

Key decisions, each of which was a failure mode when wrong:
- `startOnLoad: false` — `true` never scans code fences, only pre-existing `.mermaid` divs.
- Selector `pre code, code` — kramdown/rouge emit `div.highlight > pre > code`; `pre > code.language-mermaid` finds nothing.
- Convert the whole `<pre>`, not just the `<code>`, so the highlighter chrome disappears.
- Cache-bust the CDN URL (`?v=DATE`) and add no-cache meta tags so a stale CDN copy doesn't mask a fix.

## Verifying it actually rendered (do NOT count SVGs)

Mermaid draws its "Syntax error in text" bubble as an `<svg>` too, so `document.querySelectorAll('svg').length === 3` is meaningless. Verify by text content or screenshot. A reusable Playwright probe: see `scripts/verify-mermaid.py` in this skill (Python Playwright; run against a local file or the deployed URL; it reports SVG count AND syntax-error count AND saves a screenshot). One-time install: `python3 -m pip install playwright && python3 -m playwright install chromium`.

Local pre-flight before pushing: copy the exact diagram source into a throwaway `.html` with the same Mermaid CDN tag, open it headless, and assert zero elements containing "Syntax error". Cheaper than a Pages redeploy cycle per guess.

## Valid vs invalid Mermaid 10.x syntax that bit us

| Pattern | OK where | Breaks where |
|---|---|---|
| `note right of X: text` | stateDiagram, sequenceDiagram, classDiagram | **flowchart / graph** (generic syntax error, rejects whole diagram) |
| Unquoted label with `(`, `:`, `,`, `/`, `->`, `—`, `→`, `…` | usually | can break parser | 
| Smart quotes `" " ' '`, em/en dashes pasted from prose | — | silent parse failure |
| `subgraph ID[Title with 'quotes']` | subgraph with unquoted brackets + internal quotes | breaks; use `subgraph ID["Title"]` and drop internal quotes or switch to single-safe wording |
| `subgraph X[...]` where `X` is also a node id | — | Mermaid treats `X` as its own parent and aborts; give clusters distinct ids |
| `note right of State Name With Spaces: ...` / `style` target with spaces or `/` (stateDiagram) | simple ids only | spaced/slashed targets break state diagrams; id states without spaces |
