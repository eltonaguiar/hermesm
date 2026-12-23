---
name: webmail-cdp-automation
description: Drive Yahoo/Gmail webmail via CDP for mail tasks.
version: 1.0.0
author: Hermes Agent
license: MIT
platforms: [windows]
metadata:
  hermes:
    tags: [email, webmail, cdp, yahoo, gmail, automation]
    category: email
    related_skills: [browser-use, himalaya, email-inbox-triage]
---

# Webmail automation over CDP

## When to use

- Watching a Yahoo/Gmail inbox programmatically (e.g. job-offer follow-up, mail monitoring) and acting on matches.
- Automatically forwarding matching mail from one mailbox to a records address (no CC).
- Fanning match notifications out to secondary channels (WhatsApp, a Grok bot chat) alongside the forward.

## Job-stuff scope (user definition)

"Job stuff" = the accepted offer plus ALL its follow-ups (verification, onboarding, vetting, references, paperwork, start-date, orientation, HR coordination). Match on:
- Sender: HydroOne (`hydroone.com`), Mintz, or Acronym (substring in sender name/domain), OR
- Subject/body language: verification/onboarding/vetting terms + offer language (offer letter, offer of employment, signed/conditional offer, congratulations-on-offer) + follow-up language (follow-up, next steps, please provide, we need/require, welcome to, orientation, HR).
Job-board hunting is a separate, OFF lane — do not reactivate offer-alerting in this watch.

## Key setup — this machine

- CDP endpoint: `http://127.0.0.1:9240` (agent Chrome profile; NOT the user's default profile).
- Profile: `C:/Users/zerou/chrome-agent-profile` (Chrome launched with `--remote-debugging-port=9240`).
- Account expectations: Yahoo `eaguiar2015@yahoo.ca`, Gmail `eaguiar.work@gmail.com`.
- The existing mail watch (Yahoo+Gmail) lives at `C:/Users/zerou/AppData/Local/hermes/scripts/mail_domain_github_watch.py` — extend it, don't reinvent the connect/read scaffolding.
- The watch script runs under Hermes' own venv python, not system python. If a cron run fails with `ModuleNotFoundError: No module named 'websocket'`, pip-install `websocket-client` into THAT venv (`<hermes installs>/.../environments/<...>/venv/Scripts/python.exe -m pip install websocket-client`) — it is a missing dependency, not a login/browser failure (a cron failure of this script is rarely a browser problem: check the venv import first).

## Multiple signed-in Gmail accounts (measured 2026-12-06)

- **Select the account by DOM, never by assumption.** The agent Chrome profile holds several Gmail accounts, reachable at `mail.google.com/mail/u/<N>/`; the default `u/0` is frequently NOT the user's work account (it can be an older personal address). Map index→address by opening each `u/N/#inbox` and reading the top-right account-switcher label: elements whose `aria-label` matches `Google Account: ... (<addr>)` (fallback: `img[alt*="@"]`). Always confirm the address before trusting which inbox you are reading. Extra indexes (u/2, u/3…) frequently duplicate the primary address — dedupe by address, not by index; only distinct addresses are separate mailboxes.
- **Cheapest identity check is the tab title.** Gmail sets `Inbox - <address> - Gmail` (or `Spam - <address> - Gmail`), Yahoo sets `(N unread) - <address> - Yahoo Mail`. Reading `document.title` confirms which mailbox a tab is on before any DOM scrape, and printing it in the watch output proves which account was read - do that instead of trusting the `u/N` index.
- **Gmail's default search excludes Spam and Trash** — a message present only in Spam answers "No messages matched". Add `in:anywhere` (or `in:spam`) inside the `#search/<query>` hash to include them; `in:anywhere from:<sender>` reliably finds the whole thread including spam copies.
- A search hit is just a row — click it, then read the thread tail for body + attachments (a reply you already sent shows up there too).

## Alert content: subject AND body, not a subject echo

A follow-up alert that repeats the subject line is useless - the user needs the
actual message text to decide whether to act. Gmail list rows expose the body in
the row's `innerText`, not in the `.y6` snippet (that snippet usually just
echoes the subject). Build the preview like this:

1. Take `innerText`, collapse whitespace.
2. If the subject occurs in the text, split once on it and keep the tail.
3. Iteratively strip leading Gmail list metadata - `has attachment`,
   `attachments`, `<Mon> <day>`, month names, stray commas (3 passes).
4. Prefer the longest candidate that is not the subject itself; fall back to the
   snippet, then to the raw text.
5. Render the alert as `From | date`, then `Subject: ...`, then `Body: ...`.

Verify against real rows before shipping: run the extractor over a couple of
captured rows and eyeball that `Body:` starts at the message text ("FYI
---------- Forwarded message ---------"), not at "has attachment, Dec 4,".

## Pitfalls (each measured)

- **Yahoo message rows do not expose toolbar buttons until a message is opened.** The list view has only search/compose buttons; `Forward`/`Reply`/`Move` appear only after clicking a message row and waiting ~2-3s for the reading pane. Probe for `button[title="Forward"]` / `[aria-label="Forward"]` AFTER opening a row, not on the list.
- **React-controlled inputs ignore plain `el.value = ...`** — Yahoo's compose recipient field needs the native setter + input event, or the value is dropped on submit:
  ```js
  const setter = Object.getOwnPropertyDescriptor(window.HTMLInputElement.prototype, 'value').set;
  setter.call(el, '<dest>');
  el.dispatchEvent(new Event('input', { bubbles: true }));
  el.dispatchEvent(new KeyboardEvent('keydown', { key: 'Enter', keyCode: 13, which: 13, bubbles: true }));
  ```
- **Compose fields are `input`s indistinguishable without a stable id.** Recipient input is `#message-to-field`; send button is `[data-test-id="compose-send-button"]`. Verify these exist before scripting a forward.
- **Row text can be blank while the virtual list fills** — wait for row count (`[data-test-id="message-list-item"]`) then sleep ~1.5s before extracting sender/subject.
- **Sessions are long-lived; ensure the CDP browser is alive** (`curl 127.0.0.1:9240/json/version`) before attaching; launch Chrome with the agent profile if not.
- **A single tab can be hung while the browser is healthy.** `/json/version` answering does NOT mean a mail tab accepts commands: `websocket.create_connection` succeeds but the first `Runtime.evaluate` recv times out (`WebSocketTimeoutException`). Diagnose per page — connect to each page's `webSocketDebuggerUrl`, send `Runtime.evaluate` on `document.title` with an 8 s timeout, and treat a non-responding page as hung. Fix: `GET http://127.0.0.1:9240/json/close/<id>`, then `PUT /json/new?<url>` to reopen it, wait a few seconds, retry. Heavy mail.yahoo.com pages are the usual culprit; don't restart Chrome for this.
Do not send CC/others when forwarding to a records address — set exactly one recipient.

New pitfall: verification-match false-positives. HydroOne/Mintz domains combined with verification/onboarding/vetting keywords can flag non-verification mail (e.g. billing, invoices). Always cross-check sender address + subject stem before forwarding/alerting.

New pitfall: Grok bot offline. If the Grok bot chat at `https://grok.com/bot/9c2862ed-a9ff-4c57-913d-a1b087dbbaf5` is inaccessible, the run still carries the forward and WhatsApp alert; the GROK line in output reports the outcome.

New pitfall: patching the watch script via the patch tool fails when `read_file` reports the file as 0 bytes/empty even though it has content on disk (this happens with some non-CR/LF scripts). Use `execute_code` with an exact-match `src.count(old)` assertion and `src.replace(old, new)` instead; the patch tool's read-before-write guard will refuse otherwise.

New pitfall: when writing regex literals *into a file* via Python string replacement, a `\\w`-style escape in your Python string becomes a literal double-backslash in the file, silently breaking the regex semantics (matches a literal backslash, not word chars). After any such edit, verify the compiled pattern behaves — read the pattern back, `re.compile` it, and assert it matches the intended text — do not rely on `py_compile` alone (it passes for a syntactically valid but wrong regex).

## Reading a full thread (the alert copy is abbreviated)

The watcher's own forwards are the wrong source for detail: a forwarded "FYI" message carries only the
inner headers, so the body reads `FYI ---------- Forwarded message ----------` with nothing after it. The
original thread in the source mailbox holds the full text — go there.

1. **A backgrounded mail tab renders nothing, even though its DOM is there.** Symptom: `document.title`
is correct and `document.querySelectorAll('tr.zA').length` returns rows, but every row's `innerText` is
empty and `document.body.innerText.length` is a couple of hundred characters while `visibilityState` is
`hidden`. `Page.bringToFront` does NOT fix it and neither does `Page.setWebLifecycleState(state='active')`.
Working fix: open a NEW tab from the browser-level endpoint — read `/json/version` for its
`webSocketDebuggerUrl`, send `Target.createTarget` with the URL, then attach to that new tab's own
`webSocketDebuggerUrl` (it reports `visibilityState: visible` and renders immediately).
2. **Read subjects and bodies from the thread, not the list.** List rows: `tr.zA`, whose `innerText`
lines are sender, count, label, subject, snippet, date. Inside a thread the subject is `h2.hP`, and each
message is a `div.adn` node — take `div.adn[i].textContent`, which includes the full body plus its quoted
history. `div.a3s` only exists for the ONE expanded message; using it makes a 4-message thread look like
a single message. Return to the list with `history.back()` and wait ~4 s before clicking the next row.
2a. **Keep the CDP message-id counter in a uniquely named container.** A helper that increments a shared
`i` (or any name a loop later reuses — `for i, msg in enumerate(...)`) silently rebinds the counter to an
int, and every subsequent `Runtime.evaluate` dies with `'int' object is not subscriptable` while the page
is perfectly healthy. Use `CID = [0]` / `_next_id()` and never reuse that name as a loop variable.
3. **Search across both mailboxes before concluding a message has not arrived.** Gmail: `#search/<query>`
(the hash alone does not re-run the search on an already-loaded page — reload after setting it). Yahoo:
`/n/search/keyword=<q>`, and give it 10-18 s for the message list. Also probe `in:spam` (Gmail) and the
Spam folder (Yahoo) explicitly; a missing invitation is worth stating only after both are checked.

## Reporting: verbatim subject lines and substantive facts

The user rejects abbreviated digests. When reporting on mail:

- **Quote each subject in full, exactly as sent** — no ellipsis, no normalisation, no paraphrase, and
  keep the count/prefix out of the quoted string.
- **Give the operative facts, not a gist:** names with the role that matters, addresses, phone numbers,
  rates and dates as written, IDs, required documents, and quoted deadline language.
- **Say what is still absent**, with the exact mailbox evidence (account + search term + result), rather
  than implying everything is in hand.

## Reporting follow-ups to the user

When summarizing job follow-up mail (HydroOne/Mintz/Acronym watch), the user wants **action clarity, not a summary**:

- **State explicitly what action is required and from whom** — e.g. "reply to Sarah with your legal name + 7-year international-residence answers", "awaiting Mikhaili's confirmation on the email swap". Separate what's pending on the user's side from what's awaiting the other party.
- **Include the body of each email — especially the latest unreplied ones.** A headline/subject-only digest is useless for deciding whether to act. When a thread shows the user's own reply, check whether it actually answers the ask (a "FYI" reply that doesn't answer the questions is still pending action).
- **Distinguish replied vs unreplied threads** explicitly, and flag when the latest message is from the user (nothing to do) vs from the recruiter (action may be required).

- Send with the message as a POSITIONAL argument: `hermes send --to whatsapp "<text>"`. There is no `--message` flag; passing it makes argparse exit with a usage error and the alert is silently dropped by a script that ignores stderr.
- Discover targets with `hermes send --list whatsapp` (home channel is `whatsapp:Elton`). The command can print the target then block polling the gateway, so always run it under `timeout`.
- In long-running watcher scripts, check the subprocess return code and surface stderr; a broken notifier must never look like "no matches".

## Forward flow (verified against live Yahoo)

1. Find the Yahoo page tab, attach websocket, ensure signed in (title contains `eaguiar2015@yahoo.ca`).
2. Navigate to folder URL, wait for rows, extract sender/subject/date/uid.
3. Match rows (e.g. verification keywords, sender domain). For each new match:
   - Click the row (find by subject substring inside `[data-test-id="message-list-item"]`).
   - Wait, then click Forward button.
   - Set `#message-to-field` to the destination using the native-setter trick above.
   - Click `[data-test-id="compose-send-button"]`.
4. Dedupe: keep a state file of seen fingerprints (sha1 of source+folder+uid) so the same mail is not forwarded/alerted again.

## Reference

- `references/yahoo-gmail-selectors.md` — current verified selectors for list rows, message toolbar, compose fields.
- `references/grok-chat-posting.md` — posting into an authenticated Grok bot chat (third notification channel) via CDP each