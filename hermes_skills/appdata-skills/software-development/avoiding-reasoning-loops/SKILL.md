---
name: avoiding-reasoning-loops
description: "Use when reasoning degenerates into repeated intent lines."
version: 1.0.0
author: Hermes Agent
license: MIT
metadata:
  hermes:
    tags: [self-control, reasoning, failure-mode, agent-hygiene]
    category: software-development
---

# Breaking a reasoning loop

## When to Use

You notice your own reasoning repeating near-identical intent lines — "Let me do it. / Let me emit. /
Emit. / I'm looping. Emit." — instead of producing a tool call. Or a user reports that you looped.

## What is actually happening

The loop lives in the **reasoning block**, not the output. Tool calls still land correctly. The
failure is that the gap between "I know the next action" and "the call is emitted" fills with
narration, and each narration line is shaped like a fresh attempt.

Three amplifiers, in order of impact:

1. **Meta-instructions phrased as prose.** "Let me be terse." "Emitting." "I'm looping. Emit." — these
   are attempts to *stop* that are themselves more prose in the same shape as the loop. The exit
   condition gets absorbed into the pathology. A loop literally containing the line `I'm looping. Emit.`
   is the diagnostic signature.
2. **Step granularity.** A plan with N tiny sequential steps ("patch constant A", "patch constant B",
   "test") generates N "Let me X" sentences. With N large and each sentence interchangeable, decoding
   has no pressure to collapse them into one action.
3. **Compaction re-planning.** After context compaction, summaries assert *intent* ("you planned X")
   rather than completion, so you re-derive work you already finished.

## The fix

- **Decide and emit in one breath.** No "then I'll do Y" prelude before a call.
- **One tool call per response** when steps are independent. Batch edits into a single call rather
  than N sequential ones — the loop cannot form around a call you already made.
- **Never write an instruction to yourself about stopping.** If you notice the pattern, the correct
  response is a tool call with zero commentary about emitting.
- **Use a todo list for multi-step work.** This is the highest-leverage habit: a numbered list decouples
  step count from narration, because the plan lives in the list and does not need restating per step.
  Dropping the todo list is the most reliable predictor of a loop starting.
- **Batch the file writes.** Editing one constant per call is what creates the ladder. Read once, patch
  all sites, or rewrite the file.

## What does not work

- Telling yourself to be terse. That is another sentence.
- Re-planning before emitting. The plan is not the problem; narrating it is.
- Waiting for the loop to "resolve". It does not self-correct — there is no feedback signal inside a
  single turn, so an external observer (the user) is usually what catches it.

## The variant that reaches the user: repeated answer sentences

A loop can also leak into the final answer, not just the reasoning block: the same
three-line summary restated three to five times with small variations, or a
closing sentence like "Monitor for breakdown" repeated until the reply ends.
Users read this as the agent being broken ("HELLO?").

Rule: after writing the answer, scan it once for a sentence that already appeared
above in the same reply. If found, cut everything after the first complete
statement of the summary and stop. One summary, one closing line. Padding a reply
with restatements never adds information - if the 3-line cap is met, end the
message.

## Recognising it after the fact

Ask what the repeated lines had in common. If they were all variations of "I am about to do X", the
cause was step granularity. If they included attempts to stop looping, the cause was the exit phrase
being in the same medium as the loop. Both are fixed by emitting the call instead of describing it.
