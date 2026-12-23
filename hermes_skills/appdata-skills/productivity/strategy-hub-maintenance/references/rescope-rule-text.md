# Re-scoped rows: the RULE TEXT is render state

## The failure mode

`docs/strategies.html` and `docs/drilldown_v4.html` are upstream's strategy-hub render mirrored into
this repo. Any wholesale page copy (a re-mirror after a DSR/ledger change, a re-copy of upstream's
tree) restores upstream's PRE-re-scope rule text, so a row that the hub already re-scoped starts
publishing the withdrawn claim again while the hub, `docs/strategies.json` and the preregistration
say otherwise. Measured on EQ-05: the row was withdrawn as a survivor and renamed
`growth_vs_market_rotation`, and both pages went back to
`sector_relative_strength [proxy: QQQ vs SPY instead of SPDR sectors]` on the next page copy.
`tools/eq05_sector_proxy_audit.py --check` catches it (it fails on the withdrawn string); a hand
patch fixes the symptom and the next copy re-breaks it.

## The repair

```
python tools/sync_render_rescope_rule.py --check   # exit 1 on drift, writes nothing
python tools/sync_render_rescope_rule.py           # apply, then re-verify
python tests/test_sync_render_rescope_rule.py      # 11 cases, incl. the refusals
```

For every hub row carrying `re_scope` it re-renders from the hub of record:

| surface | field |
|---|---|
| strategies.html | visible `<span class='rule'>` cell |
| strategies.html | `rule` inside the escaped `data-detail` payload |
| strategies.html | `data-q` search index (regenerated with the builder's formula: class, agent, name, rule, id, data source, code path, falsifier - lowercased and HTML-escaped) |
| drilldown_v4.html | the card's `rule: ...` meta line |

Rules it enforces:

- **Refuse, don't overwrite.** A surface holding neither the re-scoped text nor the quoted
  `re_scope.former_rule` is reported and left byte-identical - the page diverged for a reason the
  tool does not know.
- **Judge on unescaped text.** A hand patch that writes the right claim with a raw apostrophe is the
  same claim to a reader, so it is repaired to the builder's escaping instead of refused.
- **Prove locality.** The tool re-applies its inverse replacements and requires the original row
  back byte for byte, so a "rule-only" edit cannot silently move a statistic.
- **Run `--check` in CI** (it is wired into the EQ-05 step of `.github/workflows/gates.yml`) after
  every page copy; a copy that reintroduces the withdrawn wording is then a red build, not a review
  finding.

## Escaping trap (the one that looks fine)

The row payloads are SINGLE-QUOTED attributes:

```
data-detail='{&quot;rule&quot;: &quot;... SPY&#x27;s ...&quot;, ...}' data-q='... spy&#x27;s ...'
```

A raw apostrophe (`SPY's`) ends the attribute at that character. The page still renders and the audit
that looks for a bare substring still passes, but every parser downstream reads a truncated
`data-detail` (the rest of the JSON leaks into the tag as bogus attributes) and the `data-q` filter
stops matching. `sync_render_rescope_rule.py --check` reports this as "publishes the rule with
unescaped quotes"; `python tests/test_sync_render_rescope_rule.py` pins the repair (raw -> `&#x27;`,
byte-identical to a correct render).

When adding a new re-scope, do not hand-edit: put the annotation on the hub row
(`re_scope.status`, `re_scope.former_rule`, `re_scope.artifact`) and run this tool.
