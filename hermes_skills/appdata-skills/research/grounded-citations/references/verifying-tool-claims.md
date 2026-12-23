# Verifying tool and product claims (auditing another model's answer)

When the user pastes a rival model's answer, a vendor comparison, or a "best tools for X" list, the
deliverable is an **audit**, not a summary. A citation marker (`[61][194]`) is not evidence: the
question is whether the repository exists, what its licence is, when it last shipped, and whether its
own README supports the sentence it was cited for.

## Procedure

1. **Extract the checkable claims** — every named project, version, star count, licence, benchmark,
   and quota. Opinions and architectural advice are not checkable; leave them alone.
2. **Batch the repository checks** in one shell loop, not one call per tool:

   ```bash
   for r in owner1/repo1 owner2/repo2; do
     printf '%-38s ' "$r"
     gh api "repos/$r" --jq '[.license.spdx_id // "none",(.stargazers_count|tostring),.pushed_at,.archived]|@tsv' \
       || echo "NOT FOUND"
   done
   ```

   `NOT FOUND` is a finding, not a typo to fix — see *invented tools* below.

3. **Search by name when the owner is unknown** (the answer often omits it):
   `gh search repos "<name>" --limit 5 --json fullName,stargazersCount,license`.
   A name that returns only unrelated projects (`uiautomator` viewers for a claimed desktop
   server) is unsupported, not "probably under a different org".

4. **Read the README for the specific claim**, not just the repo description:
   `gh api repos/<r>/readme --jq .content | base64 -d | head -60`.
   Claims like "60 commands", "0.2-0.9 s latency", "2M users", "byte-identical output" are
   usually *not* in the README and therefore go out as unverified.

5. **Grade every row** with the same three markers used in the deliverable:
   ✅ verified (name the artefact: repo+licence+push date, local `--version`, a measured number),
   🟡 plausible but unverified (say what would settle it), ❌ unsupported / likely invented.

6. **Report what changed as a result.** If a claim was right but the number was stale, say so and
   give the current one. If advice was wrong (e.g. recommending an unmaintained engine), give the
   replacement and the reason. A review that only scores claims teaches nothing.

## Patterns that recur (check for these every time)

- **Invented-but-plausible tools.** Models generate names with a coherent feature list and a "MIT"
  badge; the same phantom can appear in several models' answers, which makes it *feel* corroborated.
  Two independent answers citing it is still zero evidence; one 404 is decisive.
- **Stale numbers.** Star counts and free-tier quotas drift fast. Report the date you checked and use
  the live value; never repeat a quoted count without re-reading it.
- **Version drift presented as current.** "Rust-native" / "Python core" descriptions often refer to a
  different major version than the one on the package index. Check both: repo default branch vs
  `curl -s https://pypi.org/pypi/<pkg>/json | python -c "..."` (`info.version`, `requires_python`,
  and the newest release names — RCs are pre-release).
- **Licence shorthand that is wrong for the user's case.** `NOASSERTION` means *unknown*, not
  permissive; AGPL/GPL/LGPL have different obligations. Check `.license.spdx_id` rather than trusting
  the answer's label, and flag AGPL where the user ships a product.
- **Last push as the maintenance signal.** A popular repo untouched for ~2 years is fine for a
  concept and a liability for a dependency; quote the date.
- **Small projects dressed as peers.** A 28-star repo is not an alternative to a 12k-star one; say
  "experimental".
- **Claims about models' own quirks.** "Model X ignores `think:false`" or "Y returns empty for
  coordinates" must be measured locally, not repeated. A one-off probe script plus timings turns an
  assertion into evidence the user can reproduce.

## Output shape

A markdown table of `claim → verdict → reality`, one row per checkable claim, then a short
"what was folded in / what to ignore" section. Keep the user's original wording available (paste it
under `inputs/` if the deliverable is a repo) so the audit can be checked against the source.

## Scope guard

Audit the claim, never the model. "This repository does not exist" is a fact; "the model is stupid"
is not useful and does not belong in a deliverable the user may publish.
