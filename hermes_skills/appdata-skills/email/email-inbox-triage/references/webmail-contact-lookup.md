# Webmail Contact Lookup

Use when the user asks whether a person's phone, email, or other contact detail is "in my email" and no API/connector is available. Use the authenticated browser profile, not a fresh/headless browser.

## Procedure

1. Confirm the exact person/company/domain to search. If the name is common, include the known domain or role in the query.
2. Search **each signed-in account and each relevant folder** — Inbox, Sent, Spam, and All Mail where available. A thread may exist only in one account or only in Sent.
3. Gmail: open `https://mail.google.com/mail/u/<n>/#search/<query>`. Result rows are usually `tr.zA`; click the row, not a text node. Search `"Full Name"`, `from:domain`, and `to:domain` separately if the first query is empty. Check `u/0`, `u/1`, etc. independently.
4. Yahoo: open the search URL, but treat it as a search session, not a guaranteed result page. Yahoo may auto-open one matching thread and title the page `Inbox Emails (No new emails)`. Do not conclude "none" from that title; inspect the result list and open every matching conversation. The result list uses `li` rows; click the row whose text starts with the subject.
5. Yahoo Spam cannot be reached reliably by direct URL (`Navigation disabled`). Use the sidebar Spam link and then read the list.
6. Open the complete thread. Expand `Show trimmed content` / `Expand previously seen` so signatures and quoted replies are visible.
7. Extract sender address, signature block, `tel:` links, and phone-like strings from the full text. Record the **owner** of each number from the adjacent label; never assign a proctor/assistant/support number to the person being searched.

## Reporting

- Give the exact email address and where it appeared (account/folder/thread).
- If no phone exists, say "only the email address" plainly rather than implying the search was incomplete.
- If the only phone belongs to a different person, name that person and role so the user does not call the wrong number.
- Do not paste whole email bodies or unrelated personal data; quote only the contact line needed.

## Pitfalls

- A Yahoo search page that lands on a single message is not proof of one result; the search list may contain several threads.
- Gmail's visible inbox count is not a coverage count; search each account explicitly.
- SAP/SuccessFactors mail may show a recruiter's address in the body while the envelope sender is a system address. Trust the signature for the human contact, but state the envelope sender if it differs.
- DOM class names change. If `tr.zA` / `li` fails, fall back to accessibility roles, `innerText`, and visible subject text; do not keep retrying a brittle selector.
- The authenticated profile may already have the relevant page open. Reuse it; opening a second profile loses the session.
