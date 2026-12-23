# Bulk GitHub API crawls: avoid the execute_code kernel timeout

When harvesting the whole fleet in one pass — a 400+ workflow repo, a 458-dir corpus, run tables across pages — you will be tempted to write a `for` loop in a single script that paginates `gh api` until a page returns fewer than 100 rows. That pattern breaks in a hard, silent way:

- **One `execute_code` cell has a ~300 s kernel budget.** A paginated crawl over hundreds of API pages routinely exceeds it; the kernel is killed and the cell's in-memory accumulator is lost mid-crawl. You get '⏰ Cell timed out after 300s' and no partial data.
- **The failure looks like a 'slow GitHub' problem, not a code problem.** The same calls are fast individually; it is the cumulative round-trips that cross the cap.

## What to do instead

- **Prefer GraphQL.** One query returns ~100 workflows with their last runs in a single point (~4 points for 390 workflows) — a tiny fraction of the REST round-trips. This is also the cheapest on the shared API token bucket.
- **Bound each REST crawl.** If you must loop, fetch at most a few pages per call and keep state on disk (append each page's rows to a working file) rather than in the kernel — then a timeout loses only the last batch, not everything.
- **Re-read fresh after a timeout.** Never trust partial loop output; if a cell died, re-fetch the needed range in bounded calls before concluding anything about the corpus.
- **Do the heavy fetch in a background/terminal context** with its own generous timeout if a single steady crawl is genuinely required.
