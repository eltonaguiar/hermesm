---
name: blocker-web-prompts
description: "Use when a blocker needs outside research: prompt packs."
version: 1.0.0
---

# Blocker → web-AI prompt packs

Turn work that is genuinely blocked (live vendor pricing, a hosting control panel, ToS text, knowledge not in the repo)
into **paste-ready prompts** the user can drop into a web AI — each self-contained, with the exact repo URLs and file
paths to crawl, the measured facts, and the decision the answer will unblock.

Invoked as `/blockerwebprompts` (bundle). Also trigger on: "prompt I can ask a web AI", "give me prompts for these
blockers", "can I ask outside models about this".

## Shape of every answer

1. **One line per blocker naming the cost of staying blocked** (why it is worth an outsider's time).
2. **A fenced prompt block per blocker** — self-contained, no reference to our chat.
3. **A "nice-to-have" block** — 2-4 short questions that are cheap for a web AI and save a rabbit hole.
4. **One line of current state** so the user knows nothing is waiting on them.
5. **Persist the pack** to a file and commit it to the tracker repo (or write it to disk and give the absolute path), then
   quote the prompts in chat as well. The chat scrolls away; the file is what gets reused, pasted into a second model, or
   extended on the next pass. Keep earlier rounds intact and append a dated second round when new blockers appear, so a
   prompt already pasted somewhere never changes under the user.

## Rules for the prompt itself

- **Full URLs, not paths.** `https://github.com/<owner>/<repo>/blob/main/<path>` — a bare `tools/foo.py` is useless to
a model that cannot browse.
- **State the measured facts, never the summary.** Run IDs, byte counts, exact error strings, row counts, versions.
  "The writer SUCCEEDS while logging `Error: unauthorized`" beats "the pipeline is broken".
- **Ask for the deliverable, not a tour.** End with the decision shape: a table, a yes/no with steps, or a ranked
  recommendation.
- **Say what must not be guessed.** One line: "if you cannot verify a live fact, say unverified instead of estimating" —
  the single highest-value instruction; see *Answer quality* below.
- **One blocker per prompt.** Mixing a vendor-pricing question into a hosting-panel question gets a shallow answer to both.
- **Include the counter-evidence you already have**, so the model argues with facts instead of restating them.

## Answer quality — measure, then decide

- Every "current price / limit / version / support page" answer must cite the page it read. Unsourced numbers are
  fabricated far more often than merely stale.
- Models that refuse to verify ("I can't fetch pages, here is what to check") are **useful** — they hand you the
  verification steps. Models that answer confidently without sources are the dangerous ones.
- Consensus across models is a **hypothesis, not a fact**. When two models agree on a claim you can test locally
  (an endpoint, a syntax rule, a semantics question), test it before building anything on it.
- Observed failure modes: invented pricing tiers, invented support-doc URLs, invented "defunct/outage" claims about a
  live vendor, and confident platform-behaviour claims that one run log disproves.

## Dispatch routes (instead of asking the user to paste anywhere)

- `askfreellmapi` / `askg4f` / `askpollinationsandothers` — free router-backed models, no key needed.
- Multi-model compare: ask 3-4 models the same prompt, then synthesise; label the synthesis as such.
- duck.ai or another chat UI via `worthlesspieceofshitbrowser_opencode` (agent-owned browser profile, never the user's)
  when a UI-only model is wanted.
- Record which model produced which claim in the final report — an unattributable finding cannot be audited.

## Hard boundaries

- **No prompt can clear a blocker that needs an account action.** Creating a repo secret, rotating a server-side key,
  enabling a firewall rule, re-pairing a device: an outside model can only produce the diagnosis and the diff. State that
  per blocker in one clause ("this one still ends with you creating the secret") — otherwise the user reads a finished-looking
  pack as *handled* and waits for nothing.
- Never put a credential, key, token, or password into a prompt destined for an outside model. Name the secret, not its
  value.
- Never include personal data from the user's mailbox or contacts.
- Do not ask an outside model to decide something that is a business decision (revive a scrapped product, buy a paid
  vendor, change hosting) — ask it for the **inputs** to that decision.
- If the blocker is solvable locally (a run log, a `git grep`, a live probe), solve it instead of writing a prompt.

## Generate the pack mechanically, not by hand

- Build the text with **placeholder tokens** and substitute at the end (`text.replace("__BASE__", repo_url)`), never with
  an f-string. Prompts quote JSON bodies and YAML blocks, and an f-string holding `{"ok":false,...}` raises
  `ValueError: Invalid format specifier` — one round trip lost per occurrence.
- Emit two URL bases per repo so the model can actually crawl: the blob base
  (`https://github.com/<owner>/<repo>/blob/main/<path>`) and the raw base for fetching file text.
- Verify every path you cite exists before saving. Check `main` first
  (`git ls-tree -r --name-only origin/main | grep <path>`). If the file exists only on a feature
  branch (a generator added by a PR), cite the BRANCH blob/raw URL
  (`.../blob/<branch>/<path>`) and verify against that ref — a main URL for a branch-only file
  404s and wastes the round trip. A tool that is the blocker itself may legitimately not be on
  main; say so and point at the PR branch.

## Verification before reporting done

- Re-read each prompt as if you knew nothing: does it name the repo, the files, the symptom, and the decision?
- Check the paths exist on `main` (`git ls-tree -r --name-only origin/main | grep`, or `git show origin/main:<path>`) —
  a prompt pointing at a renamed file wastes the whole round trip.
- Keep the delivered block copy-pasteable: fenced, ASCII, no smart quotes, no markdown tables inside the prompt.
