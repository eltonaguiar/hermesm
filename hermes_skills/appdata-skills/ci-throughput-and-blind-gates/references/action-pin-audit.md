# Action-pin audit

A supply-chain review of a workflow estate answers two different questions, and reporting only the first is how a
repo looks clean while it deploys code through a runtime that was retired years ago.

| question | what it measures | failure it catches |
|---|---|---|
| **provenance** | is the ref immutable? | a tag repointed at malicious code (the `tj-actions/changed-files` attack) |
| **maintenance** | how old is the pinned commit, and can anything move it? | a stale dependency, a retired runtime, an unpatched action |

## Procedure

1. **Enumerate every `uses:` reference** across all workflow files. Keep the file name per ref so a finding can name
   the workflow. Local reusable workflows (`./.github/workflows/x.yml`) have no remote ref — exclude them from the
   provenance judgement but not from the count.
2. **Classify the ref.** `actions/*`, `github/*`, `docker/*` are first-party and conventionally tag-pinned (`@v4`..`@v8`)
   — that is a lower risk class, say so rather than folding it into the third-party number. A third-party ref that is
   a full 40-hex string is SHA-pinned; anything else (tag, branch, `main`, `HEAD`) is mutable.
3. **Resolve every SHA pin through the API and read its commit date and message.**
   `gh api repos/<owner>/<repo>/commits/<sha> --jq '[.commit.author.date, (.commit.message|split("\n")[0])] | @tsv'`.
   The message is what tells you whether the pin is a released tag or a prerelease branch merge — "Merge pull request
   #265 from <repo>/v4.3.0-beta" is not a release.
4. **Read the pinned `action.yml`, not just the current one.**
   `gh api repos/<owner>/<repo>/contents/action.yml?ref=<sha> --jq .content` (base64), and grep for `runs:` /
   `using:`. Compare against the same file on the default branch. A runtime the platform retired (`node12`) is a
   harder defect than an old version number, because the action is either running on a substituted runtime or one
   runner-image change from refusing to start.
5. **Check whether anything can move the pins.** `.github/dependabot.yml` existing at all is the first question;
   `package-ecosystem: github-actions` is the second. Then check each SHA pin for a trailing `# vX.Y.Z` comment —
   Dependabot uses that annotation to know which release a SHA corresponds to. **Without the annotation, adding
   Dependabot still will not bump a SHA pin**, so "add Dependabot" alone is an incomplete recommendation.
6. **Rank by consequence, not by age.** The oldest pin is not necessarily the worst pin. Rank: writes to production
   first (deploy, FTP, publish, commit), then security tooling (a scanner behind its own rules is scanning with an
   outdated signature set), then test-only actions.

## Reporting shape

Lead with the split that makes the estate legible:

> 880 refs, 19 actions, 8 third-party — **7 of 8 SHA-pinned** (provenance good), **0 branch-pinned**, **0 unpinned**,
> **0 lookalike owners**. Pin ages 37 d – 1,752 d. `.github/dependabot.yml` does not exist.

Then the single worst case, with the consequence spelled out: which workflow, which lines, what it writes to, what
runtime the pin declares versus what upstream declares today. State the negative findings too — "no branch-pinned
remote action, no unpinned third-party action, no action from a fork or lookalike owner" is the half that stops the
next reader re-running the audit from scratch.

## Pitfalls

- **A pinned beta is still a beta.** A SHA that resolves to a merge from a `vX.Y.Z-beta` branch is a prerelease, and
  pinning it does not make it a release.
- **`contents: write` in a composite action's own `action.yml` is not the workflow's permission grant** — check the
  calling workflow's `permissions:` block when the question is "what can this step do".
- **In-repo composite actions (`.github/actions/`) can pin actions internally** and are not covered by a scan of
  `.github/workflows/` alone. A pin audit that stops at the workflow tree is incomplete.
- **Do not propose dropping SHA pins to make updates automatic.** Annotate them with their release instead; that is
  the only configuration where SHA pinning and automated updating coexist.
