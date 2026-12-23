# CI YAML Best Practices

## Don't use `filter: blob:none` in `actions/checkout@v7` if subsequent steps need file contents (e.g., `requirements.txt` or `pyproject.toml` for pip caching). Git's `blob:none` filter omits file contents, so `actions/cache@v6` cannot restore pip cache keys for those files; the pip install step fails with `No file matched requirements.txt` even though the tree is present.

## Do not include files (not directories) in `sparse-checkout` patterns. Git's sparse-checkout treats path entries as directories; including a file causes `fatal: '<file>' is not a directory; to treat it as a directory anyway, rerun with --skip-checks`. Only directory paths belong in the sparse-checkout list.