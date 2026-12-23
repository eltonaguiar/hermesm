# Publishing and verifying a GitHub Pages update

The deliverable is the LIVE PAGE, not the commit. "Pushed" is not "deployed", and a green workflow run is not evidence
that the artifact changed. Every step below exists because one of those three was mistaken for another.

## The loop

1. Edit the source file (usually `docs/index.html`).
2. **Structural-verify before committing** — count tags and resolve every anchor.
3. Commit and push (token-injected remote for a non-interactive push).
4. Confirm the Actions deploy concluded successfully.
5. Fetch the live URL and grep for markers that exist ONLY in the new content.
6. Report byte size + deploy conclusion + marker counts.

## Structural verification — run it on every page edit

The patch tool anchors on a literal string. **When the anchor is an opening tag (`<section id="x">`) and the replacement
does not re-emit it, the tag is deleted** and the following section's contents are orphaned: the page still renders, but the
anchor is gone and the layout collapses. It is invisible in a diff skim, silent in the browser, and survives review unless
you count. Either re-emit the anchor in the replacement, or anchor on the *closing* tag of the previous block instead.

```python
import re
h = open("docs/index.html", encoding="utf-8").read()
o = len(re.findall(r'<section\b', h)); c = len(re.findall(r'</section>', h))
ids = set(re.findall(r'<section id="([^"]+)"', h))
nav = re.findall(r'<nav>.*?</nav>', h, re.S)[0]
links = re.findall(r'href="#([^"]+)"', nav)
print("sections %d/%d" % (o, c), "dead:", [l for l in links if l not in ids])
for t in ("table", "div"):
    print(t, len(re.findall(r'<%s\b' % t, h)), len(re.findall(r'</%s>' % t, h)))
```

Three invariants: open == close for each block tag; every `href="#x"` resolves to a real section id; the nav count matches
the number of sections you intend to be reachable. A dead anchor is the cheapest possible detection of a mis-patched
section — it catches the failure before the commit rather than after the deploy.

## Pushing without a token prompt

Set the remote with an inline token, push, then **always restore it** — a token-bearing remote persists in `.git/config`:

```bash
G="C:/Program Files/Git/cmd/git.exe"; TOKEN=$(gh auth token)
"$G" remote set-url origin "https://x-access-token:${TOKEN}@github.com/<owner>/<repo>.git"
# ... commit, push ...
"$G" remote set-url origin "https://github.com/<owner>/<repo>.git"
```

## Push races are normal here

`! [rejected] main -> main (fetch first)` occurs on any repo that bots or peer agents push to. Loop fetch → rebase → push,
bounded to three attempts, and **verify by comparing local and remote SHAs** rather than by grepping push output — git
prints hint lines even when the push failed, so a `grep` for "success" lies in both directions. For a checkout carrying
other agents' uncommitted files, see `pushing-into-busy-repo.md`.

## Verify the deploy, then verify the ARTIFACT — both

`gh run list` says the workflow finished; it says nothing about what is on the page.

```bash
gh run list --repo <owner>/<repo> --limit 1 --json status,conclusion --jq '.[]|"\(.status)/\(.conclusion)"'
curl -s "https://<owner>.github.io/<repo>/" -o v.html -w "http=%{http_code} bytes=%{size_download}\n"
for p in 'id="newsection"' 'distinctive-phrase' '12,345'; do
  printf "  %-24s %s\n" "$p" "$(grep -c "$p" v.html)"
done
```

- **Grep for markers unique to the new content**, never generic words that appear everywhere. A byte-size delta is
  corroboration, not proof — quote the marker counts.
- **Pages needs ~40–70 s after the push**; fetching immediately samples the OLD page and reports a successful deploy of
  something you did not write. Sleep ~55 s, then fetch.
- **`curl -o` with an MSYS-style `/c/...` path fails silently** under Git-Bash: curl is a native binary that does not
  translate it, so `cd` into the scratch directory and use a bare filename, or pass a `C:/...` path. A curl that reports
  `http=200` while the output file is missing is this, not a network error.
- **The same native-path trap hits `gh api --input` (and `--body-file`).** Writing the JSON payload to `/tmp/x.json`
  with a heredoc and passing it to `gh` fails with `The system cannot find the file specified`, because `gh` is also a
  native binary. Write the payload to a `C:/...` path. When a `gh api` call returns output that will not parse as JSON,
  the cause is usually an error string on stdout (this being the common one) — print the raw response before piping it
  to a parser, or the parser's traceback hides the real message.
- **`http=200` does not mean you fetched your page.** With no `404.html` in the published tree, GitHub Pages answers an
  unknown path with the **site root** and a 200, and during CDN propagation it answers with the **previous** deploy. Both
  look like success. The decisive checks are (a) the returned byte count against the committed file's own size, and
  (b) the `<title>` — neither can be satisfied by the wrong document. Measured: a first fetch returned 145 KB of
  `index.html` for a 20 KB changelog URL, 200 OK; a cache-busted retry returned exactly 19,990 bytes with the right
  title. Add `?cb=$RANDOM` and retry a few times before concluding the deploy failed.
- A marker count of `0` for a phrase you expected means the edit did not land — go back to the structural check, not to a
  re-push.

## `No artifacts named "github-pages" were found` — split the jobs

If `deploy-pages` fails with that message, look at where the upload ran. Uploading
(`upload-pages-artifact`) and deploying (`deploy-pages`) **inside the same job** races the
artifact index: the log shows `Artifact github-pages has been successfully uploaded!` and
milliseconds later the deploy step reports zero artifacts. The error text is misleading — it
suggests a GitHub outage (`Is githubstatus.com reporting issues…?`) and invites a re-run, but
**re-running the same workflow fails identically**. The fix is structural, and it is the shape
the upstream template uses:

```yaml
jobs:
  build:
    steps:
      - uses: actions/checkout@v4
      - run: python scripts/generate.py      # regenerate any data the page reads
      - uses: actions/configure-pages@v5
      - uses: actions/upload-pages-artifact@v3
        with: { path: docs }
  deploy:
    needs: build                             # separate job is what fixes the race
    environment:
      name: github-pages
      url: ${{ steps.deployment.outputs.page_url }}
    steps:
      - id: deployment
        uses: actions/deploy-pages@v4
```

`build_type` must already be `workflow` (`gh api repos/<o>/<r>/pages --jq .build_type`); confirm that
before debugging YAML, because a branch-based Pages config ignores this workflow entirely.

**A generated page needs a generator that survives partial failure.** First check whether the file
you are about to hand-edit is itself generated: if a scheduled workflow rewrites it wholesale
(`Path("README.md").write_text(...)`), a manual edit survives only until the next run. Patch the
generator and let it re-emit the file. When the build step runs a scrapers
scraper behind `continue-on-error`, a source that refuses the runner's IP silently deletes its
whole section — the table then looks like stock vanished. Carry forward the previous run's rows for
any source that returned nothing, annotated with the timestamp they were actually observed, and key
the carry-forward per source (a whole-retailer check misses the case where one query of a source
succeeds and another fails).

## The live host may not be GitHub Pages — find the real deploy path first

Before assuming the push/GHA loop above applies, confirm the domain is actually a GitHub Pages site. If the live URL serves from another provider (FTP/Apache shared host, S3, Vercel/Netlify), a GitHub push changes nothing on the live site and a green GHA deploy job is a no-op or a skip. Verify with one fetch of the live root's `Server` header, or by reading the repo's deploy tool for the upload mapping. If the deploy tool is a script with a hardcoded `UPLOADS` table of `(local_path, remote_url, tag)` tuples run over FTPS, then: (1) that table is the canonical list of what is live — add new files to it before claiming deployment; (2) it needs FTP creds (env vars) that CI may not have, so push alone can leave the page served stale; (3) run it with `--dry-run` first to validate the remote paths, then with creds, then fetch the public URL and grep for markers. Never claim "deployed" from a GitHub commit or a green workflow when the serving host is FTP — verify the public URL itself. On a busy repo where a rebase keeps conflicting on auto-generated artifacts (bot-regenerated HTML/JSON), commit the SOURCE (generator/config) only and let the bot regenerate the derivative — do not fight the rebase over the generated files.

## Two publishers, one Pages site — who is actually serving?

A 404 (or a path that flickers between live and dead) is often NOT a deploy failure — it is two deploy paths fighting over the same Pages site, each overwriting the other. GitHub Pages has exactly one served source (`build_type` and `source` from `gh api repos/<o>/<r>/pages`), so any path the non-authoritative publisher uploads is a temporary overlay until the authoritative one rebuilds.

- **Identify EVERY publisher, not just the obvious one.** One workflow deploying via `upload-pages-artifact` + `deploy-pages` (workflow build_type) and another publishing a branch with `peaceiris/actions-gh-pages` (or any branch push) target the same site. `keep_files: false` (peaceiris' default) wipes the entire branch and re-writes only the dirs that workflow copies — so every branch build deletes any path only the artifact deploy provides, and vice versa. The 404 is intermittent by construction: it exists between the branch build and the next artifact build. Diagnose by listing ALL deploy workflows and reading each one's publish source, not by re-running the failing deploy.
- **Confirm the competing publisher actually RUNS — a workflow that has not run in weeks is not the cause.** Two files can both declare a publish, but only the one firing on cadence is fighting the artifact deploy. Check `gh run list -w <workflow>` for each candidate and let recency pick the real opponent (measured: `deploy-bestiejob-page.yml` had not run since 2026-11-26, while `live_tracker.yml` ran hourly — the hourly branch pusher was the one silencing /audit). Fix the active publisher; leave the dormant one alone unless it is scheduled to resume.
- **When the branch is the effective source (legacy build_type), it must carry the whole site.** `build_type=legacy` means what is served is the branch state, so the branch publisher is the one that decides what is live. Fix the conflict by making the branch build copy the full site (including the artifact-only directories) — not by deleting the artifact deploy, which may be what keeps other paths fresh. Refresh any generated data file inside the copied tree from its true source so its timestamp matches the other surfaces; a stale generated file is its own correctness bug.
- **Add a fail-loud post-deploy guard to every publisher.** A deploy job's green status says nothing about whether a sibling deploy dropped a path. After the publish step, HEAD the URL that must exist (cache-busted) and `exit 1` if it is not 200, with retries for the Pages ~40–70 s propagation window. This converts a silent path-deletion into a red run that names the exact URL.
- **Prefer one publisher over two.** If both can publish the same content, the cleaner shape is a single source of truth (one workflow that builds the whole site and deploys it) so there is no overlay to coordinate. When legacy config forces a branch, that branch is the single source and must own the whole site.

## Gate before claiming success

The user's standard is a real commit plus a verified live artifact. Report the byte size, the deploy conclusion, and the
marker counts together; any one of them alone understates or overstates what happened.
