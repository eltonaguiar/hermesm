# Where verdicts actually live (and how not to lose a write)

The corpus has two layers, and only one of them is safe to edit.

- `WORKFLOWS/<slug>/meta.json` — **the source of truth**. Verdict, note, reviewed-at live here.
- `INDEX.json` — **generated** by `tools/build_index.py --repo-dir <corpus dir>` from those metas.

**Rule: edit the metas, then rebuild.** Writing a verdict straight into `INDEX.json` looks
successful and is then silently overwritten by the next rebuild — and because the rebuild exits 0,
the only tell is that the counts never moved.

**Rule: after any verdict change, print the verdict counter that a rebuild produced.**
A histogram (`GREEN_VERIFIED n, SILENT_FAILURE n, …`) before and after is the proof the write
landed. A rebuild that changes nothing is a failed write with a zero exit code, not a no-op.

**Rule: a verdict flip must name what the old verdict was for.** Before overwriting a card or a
sheet row, read the existing note. Shared rows get written by several agents, and the label and the
note frequently describe different concerns — a `SILENT_FAILURE` note that actually measures
runtime headroom against a timeout is a performance observation, not a masking defect, and
replacing it with `GREEN_VERIFIED` erases someone else's open finding.

When both are true (the defect you fixed is real AND their concern still stands):

1. change the field your evidence covers (usually the verdict);
2. keep their observation in the note, now with the numbers you measured;
3. say explicitly who changed what and why in the note itself, so the next reader can audit it;
4. leave their claim/review columns and any other author's columns untouched.

**Rule: quantified beats asserted.** A verdict note earns its place with measurements and their
source (`run <id> at <time>: job durations 1.0 / 17.2 / 7.2 min`), not with an adjective. Where a
number is an inference rather than an observation (queue time vs compute, median vs max), label it.

**Rule: a fix is not a verified fix until a run proves it.** Merging is not evidence. Move a verdict
to green only on a completed run whose log contains the specific marker the change was meant to
produce — and if the next scheduled run predates the merge, say the verification is still pending
instead of promoting on the strength of the PR.
