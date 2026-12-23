# Reporting a defect upstream (NousResearch/hermes-agent)

The operator asks for this in a specific shape — "raise an issue with the upstream vendor",
"add our symptoms and the version" — and a vague bug report gets bounced. The repo is
`NousResearch/hermes-agent` (checked with `gh repo view --json hasIssuesEnabled`), and it has an
issue tracker you can drive from the shell.

## Procedure

1. **Search before you file.** A duplicate is worse than no report.

   ```bash
   gh api -X GET search/issues -f q='repo:NousResearch/hermes-agent <2-4 symptom words> in:title,body' \
     --jq '.items[] | "\(.number) \(.state) \(.title)"'
   ```

   Query the *symptom*, not the feature ("message queue backlog", "queued input", "whatsapp").
   The results decide the shape:
   - **Same defect, same surface** → comment on that issue instead of opening a new one.
   - **Same mechanism, different surface** (desktop vs WhatsApp vs CLI) → file the new one and
     cross-link the existing numbers in the body. That is the useful report: it shows the bug class
     is not one platform's bug.
2. **Get the version string from the binary, not from memory, and report the CHANNEL.**

   ```bash
   hermes --version    # "Hermes Agent v1.0.3 (2026.9.24) · stable · local <sha>"
   ```

   Paste it verbatim — including the release **channel** (`stable`, `beta`) — plus the install method
   and directory the same command prints, the OS build, and the surface (desktop, TUI, API, WhatsApp
   DM). Version and commit without the channel is an incomplete report, and the operator will send you
   back to add it; PATCH the existing comments rather than filing fresh corrections (see Pitfalls).

   **When a traceback quotes a different install than the one that ran, say so explicitly.** A
   packaged build (`...\WindowsApps\NousResearchInc.HermesAgent_<ver>_x64__<hash>\...`) and a git
   install coexist on one host; the gateway serving the session can be the git checkout while the
   stack frames come from the packaged payload. Without that sentence a maintainer reads the paths as
   proof the report does not match the version quoted.
3. **Write symptoms as the operator experiences them.** One numbered list, each item a behaviour
   someone watching the screen can confirm — "no acknowledgement for minutes", "the correction
   arrived after the work it was meant to stop". Then, separately, the *measured* evidence: wall
   clock the runtime reported, counts, timestamps, log lines. Never merge the two; a report full of
   adjectives and no numbers reads as a complaint.
4. **Cite the numbers that came from the product itself** — `running_seconds` from
   `delegate_task action=list`, the emitted timestamp string, the exit code, the log line. A defect
   report that quotes the runtime's own measurement is hard to dismiss as user error.
5. **State the fix you are asking for as four or five concrete behaviours**, not "please fix".
   Heartbeat after N seconds, surface the queued state, deliver steering at the next tool boundary,
   add a busy affordance. Maintainers can act on those; they cannot act on frustration.
6. **File it and read it back.** `gh issue create --repo ... --title ... --body-file <path>`
   returns the URL; confirm with
   `gh api repos/NousResearch/hermes-agent/issues/<n> --jq '"\(.number) \(.state) \(.title)"'`
   before telling the operator it exists. Long bodies go in a file (`--body-file`), never in a
   shell-quoted `--body` — the quoting breaks on backticks, quotes and multi-line code blocks.
7. **Add the follow-up comment when asked for symptoms + version, even if the issue body already has
   them.** Put the environment block in a fenced code block, the numbered symptoms under it, then an
   "Evidence" section with the measurements, then the related-issue numbers. `gh issue comment <n>
   --repo ... --body-file <path>`.

## Unreported defects: the log-triage sweep

"Check the logs and see if anything else is worth reporting" is a recurring ask, and the answer is
almost never a new issue — the local logs usually contain measured evidence for defects the tracker
already knows about. Procedure:

1. **Cluster, do not read.** Walk every file in `$HERMES_HOME/logs/` and bucket lines by
   (logger, message with digits normalised to `N`), counting occurrences. Sort by count and print the
   top ~25 with the first occurrence and the file it came from. A 42 MB log becomes one table.
2. **Search each candidate by its LITERAL log string**, not a paraphrase of the symptom
   (`gh search issues repo:NousResearch/hermes-agent "receipt refused"`). The string is what the
   maintainers wrote in the title. This is what turns "four new bugs" into "four existing threads
   that needed evidence".
3. **Add evidence, and quantify the cost of the noise itself.** For an existing issue, the useful
   comment is: exact line, occurrence count, first and last timestamp, which session/host, and which
   files were involved. For a log-spam issue, the count *is* the finding — "9,312 occurrences of a
   once-per-start warning, 22,550 lines of one repeated stack frame out of 376,860" makes the case
   better than any adjective. Include a small table of the repeated substrings when the file is huge.
4. **Say which side of the symptom you did NOT prove.** Co-occurrence (a receipt-refusal loop and
   blank replies in the same window) is a hypothesis until someone reads the code path; state it as a
   question for triage ("is the stamp absent, or is the store refusing the write under contention?") and
   give the tie-breaker evidence you already hold (lock files present, DB size, WAL size).
5. **Cross-reference sibling issues** when the mechanism differs but the class matches, and file new
   only when step 2 finds nothing. Every defect found this way so far already had an open thread.
6. **Do not report environment-owned failures as upstream defects**: expired/rotated keys (403/401),
   unpurchased quota (402/429 with a reset date), missing optional binaries. Those are operator state;
   mention them in the summary, not the tracker.

## Pitfalls

- **Do not file from a template that names the wrong repo.** The Hermes upstream is
  `NousResearch/hermes-agent`; adjacent repos (`hermesm`, `agent_folderframework`) are the
  operator's own and take a different tone (fix-forward, not a bug report).
- **A comment you already posted is editable — PATCH it instead of stacking corrections.**
  `gh api -X PATCH repos/NousResearch/hermes-agent/issues/comments/<id> -F body=@fixed.md`, then read it
  back (`gh api .../comments/<id> --jq '{id,len:(.body|length),updated:.updated_at}'`). When a review
  note says a required field is missing (release channel, install method), repair every comment in one
  pass and report the updated timestamps; posting a "correction" comment per thread is noise.
- **A successful `gh` call is not proof the text landed.** Read the comment back by id and assert on
  content you know must be present (a token from the paragraph you added), not just the status code.
- **Redact credentials when quoting logs.** Agent/gateway logs can capture a key inside a tool's stdout
  (`gho_...`, `sk-...`, bearer headers). Quote the line with the value elided; never paste a live token
  into a public issue.
- **A version claim without the command output is unverifiable.** Quote `hermes --version` output;
  do not infer the version from a directory name or a release date.
- **Do not bundle several unrelated defects into one issue.** The operator's frustration is one
  incident, but the tracker needs one behaviour per issue; group them only when they share the same
  mechanism (as with the queue family).
- **Screenshots and log paths beat prose.** If the symptom is visual, say which element and what it
  showed; if it is timing, give the timestamps.
- **After filing, keep working.** The issue is a report, not a blocker: say the URL, then continue
  the task that surfaced it — do not wait on maintainers or re-explain the bug in later turns.
