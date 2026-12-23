# Third-party trading toolkits: install, prove, then drive one real chain

When the user points at someone else's trading skill/repo ("try this") the deliverable is not a summary of
its README. It is: the repo runs on this host, its own tests pass, and one full chain has produced numbers
from live data that you can quote. Anything short of that is a repo that looks installed.

## 1. Inventory before assuming scope

Read the tree from the GitHub API (`/repos/<o>/<r>/git/trees/<branch>?recursive=1`) before cloning: the file
list tells you whether it is prose skills, runnable tools, or both, and the `tests/` fixtures tell you which
data feeds it expects. `Jakeschincariol/day-trader-skill` = 11 skills, ~11 Python tools, 315 tests, fixtures
per skill. `Jakeschincariol/arena-skill` = one state machine (`bracket.py`) plus a prompt library.

## 2. Run the vendor's own test suite first

It is the cheapest evidence that the tools work and it localises the environment breakage:

```bash
git clone --depth 1 <url> C:/Users/<user>/repos/<name>
cd C:/Users/<user>/repos/<name>
python -m pytest -q -p no:seleniumbase -p no:cacheprovider -c <ini outside the repo> tests
```

Pitfalls that cost a run each:

- **A `pytest.ini` in the user home becomes rootdir for every nested run.** Its plugins load too, and the
  seleniumbase plugin raises `argparse.ArgumentError: argument --browser: conflicting option string` before a
  single test is collected. Disable the plugin (`-p no:seleniumbase`) and point `-c` at an ini file OUTSIDE the
  repo (e.g. in scratch) so the vendor's root stays clean.
- **Never leave `pytest.ini` or `.pytest_cache` in the vendor checkout.** Repos that assert their own root
  contents (`sorted(os.listdir(ROOT)) == [...]`) fail on your artefacts, not on their code: 314 passed / 1
  failed from a stray `pytest.ini`, then another failure from `.pytest_cache` after removing it. With both gone
  and `-p no:cacheprovider`, 315/315 pass. Re-run to green before judging the repo — a failure you created is
  not a finding.
- `--timeout=` is not installed everywhere; a bare `-q` run finishes in ~13 s on these suites.

## 3. Install as Hermes skills so future sessions can drive them

`cp -r <repo>/<skill-dir>  C:/Users/<user>/AppData/Local/hermes/skills/<name>` for each directory holding a
`SKILL.md`, dropping `__pycache__`. Verify with `skill_view(<name>)` — a skill that loads is installed; a folder
listing is not proof.

## 4. Drive one complete chain on live data

Multi-tool kits are pipelines where each tool writes a JSON the next one reads (`watchlist -> entry -> plan ->
timemachine -> orders -> risk`). Running one tool proves nothing; run the chain end to end on one symbol and
quote what each stage printed:

```bash
python trader-scanner/scan.py universe                 # symbol lists (Nasdaq Trader)
python trader-scanner/scan.py daily --symbols SPY,QQQ,META,TSLA --show 3
python trader-entry/entry.py watchlist                 # status per hit
python trader-entry/entry.py check <TICKER> --write    # required before exit can plan
python trader-exit/exit.py plan --write                # stop / target / R / flat-by
python trader-timemachine/timemachine.py run --plan trader/plan.json
python trader-budget/size.py --budget 10000 --write
python trader-risk/check.py
```

Prerequisites and argument traps:

- **A rules file is required before sizing/risk.** Copy `config.example.json` to `trader/config.json` and set
  `sec_user_agent` to the user's real name+email (SEC requires it). Without a budget in config or a
  `trader/portfolio.json`, the risk tool exits 1 with "nothing to check the orders against".
- **`--whole-shares` / `--top` / `--cents` only exist in `--weights`/`--targets` mode** — they error in
  single-plan mode, so size the plan without them.
- **The risk gate is honest about the clock, not about your intent.** A plan built after the close blocks with
  "the market is closed (... New York; the session is 09:30 to 16:00)". That is the tool working; report it as
  the demo result instead of overriding the rule.
- Free Yahoo data is unofficial and lags; the tools say so themselves. Repeat the seed on any simulation run.

## 5. Report the verdicts verbatim, including the ones that kill the trade

The expensive part of these kits is that they say no. One live setup printed: target first 7.4 %, stop first
33.7 %, green 45.2 %, average R -0.009, and a 58-session history of 26 fires at 4 target / 13 stop -> verdict
"Strongly toward the stop". Quote the odds, the R and the verdict line as printed; do not upgrade a coin flip
into an edge, and do not hand the user a sized order for a plan the odds reject. Where the kit blocks (risk
window, missing config), say which gate blocked and what it needs — that is the useful output.
