---
name: job-board-apply
description: "Apply on LinkedIn/SmartRecruiters via logged-in Chrome."
version: 1.0.0
author: Hermes Agent
license: MIT
metadata:
  hermes:
    tags: [careers, job-application, linkedin, smartrecruiters, browser-automation]
    related_skills: [browser-use, apply-to-jobs, search-recent-jobs]
---

# Job-Board Apply (logged-in Chrome via chrome-devtools CLI)

## When to Use

- The user asks to apply to a LinkedIn job (Easy Apply) or a SmartRecruiters
  one-click posting through their already-logged-in Chrome.
- The user hands you a job URL and says "apply / fill this" and it is not a
  `greenhouse.io` board (use `apply-to-jobs` for Greenhouse).
- The user asks to harvest un-applied developer/admin roles from a LinkedIn search
  (see `references/linkedin-harvest.md`).
- Not for: Greenhouse API flow (→ `apply-to-jobs`), or scraping postings without
  applying (→ `search-recent-jobs` / `indeed-*`).

Apply to postings on LinkedIn Easy Apply, SmartRecruiters one-click, and similar
form-based ATS using the user's **already-logged-in** Chrome. This skill is the
control layer; the browser-attach mechanics are in `browser-use` (Chrome 136+
section). Use this instead of Greenhouse's API flow (`apply-to-jobs`) for anything
that is not a `greenhouse.io` board.

## Non-negotiable: control the DOM, not pixels

Drive the page with the `chrome-devtools` CLI. **Do not use `computer_use` pixel
clicks / drags on Chrome for form filling.** Pixel clicks land stale (the page
re-renders or scrolls between capture and click), a stray drag on a modal fires a
"Save this application?" prompt, and the user finds the flailing unacceptable.
Reach for `computer_use` only for the one-time chrome://inspect toggle (see
`browser-use`), never for the application itself.

## Attach (once per session)

1. In the user's running, logged-in Chrome, open `chrome://inspect/#remote-debugging`
   and tick **"Allow remote debugging for this browser instance"** → shows
   `Server running at 127.0.0.1:9222`.
2. `npm i -g chrome-devtools-mcp@latest` (once per machine).
3. `chrome-devtools start --autoConnect --headless false` then `chrome-devtools status`.
4. `chrome-devtools list_pages` → note the pageId of the job tab.

If `start` complains `Could not find DevToolsActivePort`, the chrome://inspect
checkbox is not ticked (or Chrome was relaunched since). Re-tick it; do not fall
back to relaunching Chrome with `--remote-debugging-port` — it is ignored on the
default profile (Chrome 136+).

## CLI command reference

```bash
chrome-devtools list_pages                              # find pageId
chrome-devtools take_snapshot <pageId>                  # accessibility tree with uid=… per node
chrome-devtools click   <pageId> <uid>                  # click by uid (best)
chrome-devtools fill    <pageId> <uid> "value"          # set input/textarea/select
chrome-devtools evaluate_script "() => ({...})" --pageId <pageId>   # read DOM / text
chrome-devtools navigate_page <pageId> --type url --url "<url>"
chrome-devtools take_screenshot <pageId> --filePath <abs.png>
```

Positionals first, flags with `--`. Grep the snapshot for the element instead of
guessing uids:
```bash
chrome-devtools take_snapshot <pageId> | grep -iE 'button "(Next|Back|Review|Submit|Easy Apply|Apply)"'
```

## LinkedIn Easy Apply flow

1. On the job page snapshot, find `button "Easy Apply to this job"` → click it. (If it
   says only `Apply` and does not open the Easy Apply modal, it is an external-ATS
   redirect — report that rather than fighting it.)
2. Modal walks `/4 pages`:
   - **1/4 Contact info** — prefilled from the LinkedIn profile (name, email, phone). `Next`.
   - **2/4 Resume** — a resume is preselected, but it may be the WRONG one (the parser
     can leave a stale choice). Verify the chosen resume is the role-relevant one; the
     radio list can be long. `Next`.
   - **3/4 Top choice (optional)** — check "Mark job as a top choice" if the user wants
     extra visibility; if the click won't take, skip it and go `Review`.
   - **4/4 Review** — read back the resume filename and contact values, then `Submit application`.
3. Confirm the modal closes and the job shows applied (Apply button replaced / "Applied"
   badge appears). Report role + company as done.

## SmartRecruiters one-click apply

- The page auto-parses the uploaded resume into Personal info + Experience + Education.
  Personal info and current roles usually come through clean; the **older / "previous
  relevant experience" one-liners get mangled** (junk titles like "Sr. BA", "Data
  Scientist", truncated descriptions like "500.", empty required dates).
- Fix the mangled entries **from the resume — do not just delete them.** User preference:
  "you cant just delete the entries, update from my resume." Edit each mangled entry
  (`Edit experience …` → correct Title/Company/From/To/Description via `fill` → `Save`),
  or add the missing one with `Add`.
- Cancel genuinely stray *open editor forms* (empty required fields that were never a real
  role) — but do not delete saved roles that came from the resume.
- Legal/attestation screening questions (prior employment, export-control citizenship,
  government employment, debarment): leave standard answers unless the user says
  otherwise. Only ask about genuinely personal ones (willing-to-relocate, gender). Never
  guess a legal attestation.
- Fill the signature name field, the date, tick the privacy-notice box, then `Submit`.

## Pitfalls

- **Applied-status is per-card text, not a reliable filter.** In a LinkedIn search list,
  read each card's innerText for the `Applied` badge; a card with `Viewed`/`Saved`/`Be an
  early applicant` but no `Applied` is still un-applied. See `references/linkedin-harvest.md`.
- **`li.jobs-search-results__list-item` / `data-occludable-job-id` selectors are gone** in
  current LinkedIn — class names are randomized (e.g. `ekfjzm`) and links carry
  `currentJobId=<id>`. Extract job ids via `innerHTML.match(/currentJobId=(\d+)/g)` and
  pair to card text by order. Do not hardcode obfuscated class names.
- **A long resume list pushes the modal's Next/Submit below the fold and out of the AX
  tree.** Don't pixel-scroll hunting them — snapshot and grep for the `Next`/`Submit
  application` uid, or click it by uid.
- Same lesson across LinkedIn and SmartRecruiters: **verify the auto-selected resume is the
  right one before submitting** — the default is often stale.

## User context (Elton)

- Resume: `C:\Users\zerou\Downloads\Elton Aguiar Resume - ServiceNow Dev- Nov 4 2026.docx`.
- Address: 55 Centre Avenue Unit 1405, Toronto, Ontario M5G 2H5.
- LinkedIn Easy Apply prefills email + phone (6474546666); address often needs fixing.
- Target: ServiceNow developer/admin/technical-consultant roles, Toronto or Canada-remote.
  Exclude Business Analyst, Architect, and companies Acronym Solutions and Rexall.
- Wants end-to-end execution — apply, don't stop for low-stakes choices. Ask only for real
  unknowns (legal attestations, personal yes/no like relocation).

## References

- `references/linkedin-harvest.md` — extract un-applied dev/admin roles from a LinkedIn
  search (job-id ↔ card pairing, Applied-badge detection, pagination).
