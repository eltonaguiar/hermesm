# Verifying ServiceNow identifiers before using them in a guide

Guides rot in a specific way: an invented table or field name survives because it *looks* like every
other `alm_`/`sys_`/`em_` name around it, and nobody can check it by reading the page. The vendor's
rendered docs cannot be fetched programmatically, so verification has to go through the docs source.

## The source of truth

| Source | Usable? | Why |
|---|---|---|
| `docs.servicenow.com/...` | **No** | JS-rendered app: `curl` returns a ~140-char shell, headless browser returns `Skip to main content` |
| `github.com/ServiceNow/ServiceNowDocs` (`markdown/**`) | **Yes** | The vendor's own docs repo, plain markdown, greppable via raw fetch |
| `support.servicenow.com` KB articles | Weak | Login/JS walls, and a KB article is citable only after you have read it, not its search snippet |
| `gh search code --repo ServiceNow/ServiceNowDocs` | Yes, low quota | Errors out after a handful of queries; use for spot checks only |

Branch names are release codenames (`australia`, `zurich`, …), not `main` — list with
`gh api repos/ServiceNow/ServiceNowDocs/branches --jq '.[].name'` when a fetch 404s.

```bash
REPO=ServiceNow/ServiceNowDocs; B=australia
# 1. list a product's topic files
gh api "repos/$REPO/contents/markdown/it-operations-management/discovery?ref=$B" --jq '.[].name'
# 2. fetch the one you need
curl -sL "https://raw.githubusercontent.com/$REPO/$B/markdown/<dir>/<file>.md" -o t.md
# 3. the actual test: does the identifier appear at all?
grep -ci "install_substatus" t.md      # 0 = not citable
```

## Verified identifier table

Checked against the docs source. "0 hits" means absent from the repo — not proof the field is
impossible in some instance, but proof it cannot be cited as documentation.

| Identifier | Hits | Verdict |
|---|---|---|
| `install_status`, `substatus` (asset lifecycle) | present | **real** — the asset State/Substate fields |
| `install_substatus` | **0** | invented |
| `alm_asset_model` | **0** | invented — models are `cmdb_model`, hardware models extend `cmdb_hardware_product_model` |
| `cmdb_hardware_product_model` | present | real |
| `sys_mid_server` | **0** | invented — MID records are `ecc_agent` (10+ hits) |
| `ecc_agent` | present | real |
| `sam_sw_reconciliation_result` | **0** | invented — **and the proposed `samp_reconciliation_result` also returned 0**, so neither is citable |
| `em_correlation_rule` | **0** | invented — *and* the proposed `em_alert_correlation_rule` also returned 0 |

Two rows above matter most: they are cases where a plausibly-named replacement was **as undocumented
as the thing it replaced**. A reviewer's correction is a claim like any other.

## Verification discipline

1. **Count occurrences, do not eyeball the page.** A field name that appears nowhere in a 48 KB
   reference topic is not in the docs.
2. **Check the guide's own line before editing.** Read the offending passage verbatim; one reported
   "4-row impact matrix" was a 3-row table in the file, so the defect was the reviewer's.
3. **Do not substitute an unverified name.** Either drop the identifier, or write the concept generically
   (`the model table`, `the MID Server record table`) and add "verify in your instance".
4. **Record the verdict per claim, not per guide.** A guide can be entirely correct on plugin IDs and
   wrong on table hierarchy; an overall "mostly accurate" score hides the row that will mislead someone.
5. **Re-verify after deploying.** Grepping the live page for the corrected token (with a cache-busting
   `?v=$(date +%s)`) is the only proof the fix reached readers; the deploy's green badge is not.

## Why a multi-model critique needs this

Asking several models to audit a guide produces useful *candidate* defects and unreliable *verdicts*:
prose quality does not correlate with accuracy, and a fluent answer that names the wrong table reads
better than a one-line "I could not confirm this". Treat every model answer as a lead, verify each
against the docs source, and keep `unsupported` as a first-class result rather than a failure.
