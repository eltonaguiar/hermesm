# Yahoo / Gmail webmail selectors (verified 2026-12-03)

Live-verified against Yahoo mail on the agent Chrome profile (CDP 9240).

## Yahoo — message list (mail.yahoo.com)

- Row: `[data-test-id="message-list-item"]`
- Sender cell: `[id^="email-sender-"]` (`title` attr holds the email)
- Subject: `[id^="email-subject-snippet-"]` (attr `title` or textContent)
- Date: `[id^="email-date-"]`
- Message URL shape: `/messages/<id>` (row click opens reading pane)

Wait for row count before extracting; then sleep ~1.5s so sender/subject cells fill.

## Yahoo — opened message toolbar (appears only after opening a row)

- Forward: `button[title="Forward"]` or `[aria-label="Forward"]`
- Reply: `button[title="Reply"]`
- Toolbar container: `[data-test-id="message-toolbar"]`

Probe AFTER opening a message — the list view has none of these.

## Yahoo — compose (forward) view

- Recipient input: `#message-to-field`
- Send button: `[data-test-id="compose-send-button"]`
- Scheduled-send menu: `[data-test-id="scheduled-send-menu-button"]` (ignore)

Recipient is React-controlled: use the native value setter + input event (see SKILL.md).

## Gmail (mail.google.com/mail/u/1)

- Row: `tr.zA`; sender: `[email]`; subject: `.bog`; date: `.xW`; snippet: `.y6`
- Inbox: `#inbox`; Spam: `#spam` (append to `GMAIL_BASE`)

### Body preview from a list row (for alerts)

`.y6` often just echoes the subject (measured 2026-12-06) — it is NOT a reliable body.
Extract the real body from the row's `innerText`: the text is `Sender, me N, <subject>, has attachment, <date>, <body...>`.
Algorithm: split on the subject, take everything after it, strip leading metadata tokens
(`has attachment`, `attachments`, day/month tokens, `<Mon> <day>` dates) up to 3 times, then
use the result if it is not merely a subject echo; fall back to the raw text. This yields a
clean body preview for e.g. Hydro One verification/onboarding alerts.

## Session check

Signed-in title contains the account email (`eaguiar2015@yahoo.ca` / `eaguiar.work@gmail.com`).
