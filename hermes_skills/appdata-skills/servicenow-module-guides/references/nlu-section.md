# NLU Section Content Pattern (AI Guide)

## Required subsections

| Subsection | Heading | Purpose |
|------------|---------|---------|
| Core building blocks | `## Core building blocks` | Table: NLU Model (sys_nlu_model), Intent (sys_nlu_intent), Utterance (sys_nlu_utterance), Entity (sys_nlu_entity), Vocabulary |
| Utterance guardrails | `## Utterance guardrails (ServiceNow-enforced)` | Table: min 5 per intent (15+ recommended), max 25 words/200 chars per utterance, max 750 intents/20000 utterances per model, performance ceiling ~300 intents/4500 utterances |
| Entities | `## Entities — system vs user-defined` | Table: System (DATE, TIME, LOCATION, NUMBER, EMAIL) vs User-defined (Simple, Mapped, Pattern/regex, System-derived, Open-ended) + slot-filling explanation |
| Vocabulary | `## Vocabulary & Vocabulary Sources (@ symbol)` | Acronyms/synonyms mapping, @vocabName table reference (e.g. @cmdb_ci_appl) |
| Intent Discovery | `## Intent Discovery & Conflict Review` | Scan incident/case records to suggest new intents, flag overlapping utterances via issue cards |
| NLU vs Now Assist | `## Traditional NLU vs Now Assist (LLM topic discovery)` | Comparison table: deterministic vs LLM, training effort, best for, risk |
| Build loop | `## Building a model — the practical loop` | 7 steps: scope → intents → utterances → entities → vocabulary → train/test → publish |

## Key facts (verify per instance)

- **NLU Workbench**: requires nlu_admin role. Powers Virtual Agent topics and AI Search.
- **Model Groups**: group models by language so one VA topic works across languages.
- **Intent**: user's goal, maps 1:1 to a Virtual Agent Topic.
- **Entity**: annotated words capturing context, enables slot-filling (skips VA prompts).
- **Vocabulary @vocabName**: reference a table directly in utterances (e.g. @cmdb_ci_appl) without hardcoding records.
- **Now Assist**: LLM-based topic discovery + dynamic slot-filling; supplements or replaces traditional NLU; hybrid architecture recommended.