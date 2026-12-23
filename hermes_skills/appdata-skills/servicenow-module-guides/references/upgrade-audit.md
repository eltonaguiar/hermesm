# Skipped-Changes / Upgrade Audit Content Pattern

## Required content

| Element | Where | Content |
|---------|-------|---------|
| Logged table | `sys_upgrade_history_log` | One record per skipped object with disposition and resolution action |
| Customer Updates table | `sys_update_xml` | Tracks customized objects; upgrade skips changes to objects with current version here |
| Upgrade History record | `sys_upgrade_history` | Has "Skipped Changes to Review" related list per release |
| Navigation | All → Upgrade Center → Upgrade History | Or Review Skipped Updates in Upgrade Monitor after upgrade |

## Resolution options (Resolution list)

| Resolution | Meaning | When to use |
|------------|---------|-------------|
| Not Reviewed | Defer decision | Still open / needs more analysis |
| Retain | Keep customization, ignore base change | Customization must be preserved |
| Retain by merging | Click Resolve Conflicts, diff base vs custom, merge fields | Base has updates that should be incorporated |
| Revert | Overwrite customization with base version | Base version is correct, customization no longer needed |

## Dispositions

Not Reviewed / Skipped / Skipped Error / Skipped Manual Merge / Retrieved

## Critical caveat

`update_synch` is NOT set on `sys_upgrade_history_log` by default — resolutions/comments do NOT travel in update sets. Propagate configuration decisions (merged/reverted records) via update sets, not the log.

## Audit trail — what you can prove

1. sys_upgrade_history_log — every skipped object, disposition, resolution action, comments
2. Upgrade History record → Skipped Changes to Review — per-release conflict view
3. sys_update_xml — proof of what was customized (baseline for why skipped)

## Best practices

- Freeze Dev before clone-down
- Review skipped records on the clone before the real upgrade
- Make a local update set current before resolving skipped records
- Add comments explaining each resolution (audit trail)
- If ignored: customization is retained; reappears as skipped only if base modifies it again in a future release