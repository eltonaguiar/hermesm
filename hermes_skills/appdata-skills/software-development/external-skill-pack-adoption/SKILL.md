---
name: external-skill-pack-adoption
description: Use when adopting a third-party skill pack.
version: 1.0.0
author: Hermes Agent
license: MIT
platforms: [windows, macos, linux]
metadata:
  hermes:
    tags: [skills, adoption, vendors, testing, install]
    category: software-development
    related_skills: [subagent-orchestration, hermes-agent]
---

# External skill-pack adoption

## When to Use

Use when the user points at a repo that ships agent skills as a pack ("try this", "install skill", "look into
this one too") and expects it to be judged and wired up, not just cloned: `SKILL.md` per capability plus a
Python/Node tool per skill. Also use when comparing two repos in the same family where one is the sequel.

For repos that ship agent skills as ready-made packs (a `SKILL.md` per capability plus a Python/Node tool
per skill, e.g. the Jakeschincariol `trader-skill` / `day-trader-skill` / `arena-skill` family). The job is
not "clone it and say it works" — it is: prove the suite runs, prove the tools run on THIS host's real data,
then install only what is new.

## Procedure

1. **Inventory before cloning.** Read the tree from the GitHub API so you know what you are taking on (skill
   count, test count, fixtures, whether any of it is finance/network code at all):

   ```python
   repo = api(f"/repos/{owner}/{name}")
   tree = api(f"/repos/{owner}/{name}/git/trees/{repo['default_branch']}?recursive=1")
   ```

   Check `pushed_at` across the pack's sibling repos before installing several of them — the family often
   ships near-duplicates where one repo is the newer version of the other's skills.

2. **Clone shallow and run the FULL suite before reading any SKILL.md.** A pack that cannot pass its own
   tests is not adoptable, and the suite is the fastest way to find out how the tool boundary is mocked.

   ```bash
   python -m pytest -q -p no:seleniumbase -p no:cacheprovider -c <clean.ini> tests
   ```

   `-p no:seleniumbase -c <clean.ini>` is mandatory on this host: a global `~/pytest.ini` loads the
   seleniumbase plugin, which raises `argument --browser: conflicting option string: --browser` before
   collection. Point `-c` at any file outside the repo (`[pytest]` plus nothing else) so the pack's own
   root-directory assertions still see a pristine tree, and delete `.pytest_cache` before re-running a test
   that asserts the repo root contains only the pack's own directories.

3. **Run each tool against live data, not only its fixtures.** Fixtures prove the parser; only a live call
   proves auth, endpoints and rate limits from this host. One call per skill, cheapest subcommand first
   (`--help`, then a listing/scan/report). Record the actual numbers in the report.

4. **Install only the new skills, and say which version won.** Copy each `trader-*` (or equivalent) folder
   into `C:/Users/<user>/AppData/Local/hermes/skills/` with `ignore_patterns("__pycache__")`. When two repos
   in the family share skill names, compare `SKILL.md` byte sizes and `pushed_at` and install the newer copy
   once — do not let a second copy of `trader-risk` overwrite the first. Report count installed and count
   skipped-as-duplicate.

5. **Confirm they actually load.** `skill_view(name)` for one installed skill returning non-empty content is
   the only proof the frontmatter parsed; the skills index refreshes after the system prompt is built, so
   `skills_list` can lag and show nothing.

6. **Record the findings somewhere durable** (COMS note, or the repo's own `updates/` directory): test
   counts, the live-run numbers, the gaps you found, and which of the pack's claims are process rather than
   edge.

## If the pack is a tournament harness, not a tool pack

Some packs (`arena-skill` and its kin) ship no domain code at all — they are a bracket that makes N
subagents answer the same task differently, then attacks and judges the answers. Judge them as process
and say so: zero market data, zero backtest, zero price logic is a prompt harness, not an edge. Run it
anyway if the task is genuinely open-ended ("design a strategy"), because the attack round catches
unverifiable claims a single pass misses — and report the sub-agent cost you measured (a 16-agent bracket
is 91 calls in 16 waves).

Operating rules for a bracket run live in `references/spec-tournament-operation.md`: the file-on-disk
contract, artifact verification between phases, phase-ordering hazards, pick-debate vs spec-tournament
sizing, spawn 429/idle recovery, and the rule that a judge's score is uncorrelated with profit.

**A strategy-spec tournament does not count as a pick debate.** If the user asks whether you ran an
"arena debate" after homework candidates exist, start a *new* small bracket whose task is "pick one
paper candidate from these measured quotes". Pointing at a prior ETF-strategy champion is the wrong
artifact.

**The four git remotes are not the four skill clones.** `findtorontoevents_antigravity.ca` /
`antigravity_review_Nov192026` / `BESTIEJOB` / `AGENT_FOLDERFRAMEWORK` have no pick emitter except FTE's
research page (treat as 0/N money-ready). Arena / trader-scanner / TradingAgents / Trading-R1 are a
different four. Name which set you are running before spawning.

**The verdict is the backtest, not the bracket.** Score the survivors on real data before repeating any
claim the judges made. A spec that wins on specification quality can still lose to buy-and-hold, and a
"fixed" spec can ship code that does not contain the fix.

## Registry installs (`npx skills find` / `npx skills add`)

When the user says "find us a skill for X" or points at skills.sh, use the registry CLI instead of
browsing repos by hand:

1. **Search several keywords, not one.** `npx -y skills find "<topic>"` prints `owner/repo@skill`,
   install count and the skills.sh URL. The domain word, the tool word and the job word return
   different sets (e.g. `trading`, `backtesting`, `quantitative trading`, `market sentiment`), and the
   best hit often appears only under one of them. Keep every query short — two words beats a sentence.
2. **Read before installing.** The skills.sh page renders the SKILL.md body and the security-audit
   rows; open the top 3-4 candidates there. Reject catalog skills that only enumerate vendors/links and
   keep the ones whose body is a runnable procedure with numbers and gates.
3. **Install with the CLI, not by copying.** `npx -y skills add <owner/repo> --skill <name>` (or the
   GitHub URL) installs to `~/.agents/skills/<name>` and symlinks it into every detected agent,
   Hermes Agent included — no manual copy into the profile's `skills/` dir and no frontmatter edits.
   The CLI prints the install path and the targets; capture it in the report.
4. **Verify it loads:** `skill_view(name)` returning real content is the only proof the symlink and
   frontmatter resolved.
5. **Say why the rejects were rejected.** Install counts make an empty skill look authoritative; record
   the one-line reason per candidate so the next pass does not re-evaluate them.

Pitfall: install count is popularity, not correctness — a 19K-install "frameworks" skill and a
29-install skill on exactly your bias topic can both be worth reading, and neither is worth running
before you have read the body.

## What to report per pack

- suite result (`N passed`) and the exact command that produced it;
- one live-run table: skill → command → what it actually returned;
- features that are **not** present despite the README (a "100 strategies fight" harness with no market data,
  no backtest, no price logic is process, not edge);
- setup gaps that need a config file before the tool is usable (a portfolio/account JSON, a
  `sec_user_agent`);
- overlap with skills already installed.

## Pitfalls

- **A pack that tells you not to take the trade is working, not broken.** A time-machine/monte-carlo tool
  that returns stop-first odds far above target-first and a negative average R has done its job; report the
  number, do not hunt for parameters that make it look better.
- **A subagent that replies with the answer has not delivered it.** Roughly four in ten children return a
  full solution in chat and write no file, and a smaller share reply `DONE` with nothing on disk. Verify
  every expected artifact path after each wave and re-dispatch the missing ones with "the file is the
  deliverable, do not paste it in your reply" before advancing a phase.
- **Do not judge a pack by its README's tables.** The marketing table lists every skill; the shared ones may
  be older copies of skills already installed from the sequel repo.
- **Fixture-only demos must be labelled as such.** "Screener passes 2 of 5" against `tests/fixtures/` says
  nothing about live market data; say which one you ran.
- **Never install into another Hermes profile's directory.** Only the active profile's `skills/`.
- Skills that need a per-user identity (`SEC_USER_AGENT`) should be given a real name+email in the pack's
  config, not the example placeholder — SEC rejects placeholder agents and the tool fails later, confusingly.
