---
name: certification-aligned-interview-prep
description: Create interview prep with certification exam alignment.
version: 1.0.0
author: opencode
license: MIT
tags: [interview-prep, certification, csa, cad, servicenow]
related_skills: [servicenow-docs]
---

# Certification-Aligned Interview Prep Content

## When to Use
Use this skill when creating interview preparation materials (integrations, code deployment, custom application development, data management) that need to map to official ServiceNow certification exam blueprints (CSA, CAD).

## Procedure

1. **Find the Official Blueprint**
   - Go to `learning.servicenow.com/lxp/en/credentials/`
   - Search for the certification (e.g., "CSA Mainline Exam Blueprint", "CAD Mainline Exam Blueprint", "CIS-ITSM Mainline Blueprint")
   - Extract the exam domains table: domain name, weight (%), and sub-topics
   - Record the KB article number for citation

2. **Add Mermaid Diagrams**
   - Add at least one Mermaid diagram per guide page: table hierarchy (graph TD), state lifecycle (stateDiagram-v2), or process flow (flowchart TD)
   - Diagrams render on GitHub Pages; keep them simple and labeled
   - Add `note` annotations for exam-relevant callouts

3. **Create the Alignment Table**
   - Map each guide section to its exam domain
   - Include: Guide Section | Certification Domain | Exam Weight | What's Covered

4. **Add Out-of-Box Values & Dropdowns**
   - Add a section listing OOB choice list values, states, subtypes, and identifier rules
   - Include table name and field name for each value (e.g., `incident.state`, `cmdb_ci.install_status`)
   - Note that values vary by release; verify against the instance

5. **Add Official Preparation Courses**
   - List the courses recommended by the blueprint
   - Add exam guidance statement about official training materials

6. **Page Structure (Consistent Template)**
   - `## Purpose` — what the page covers and why it matters for interviews
   - `## Contents` — auto-generated ToC
   - Topic sections
   - `## Out-of-Box Values & Dropdowns` — choice lists, states, identifier rules
   - `## Collapsible Labs` — hands-on labs
   - `## Key Tables` — system tables relevant to the topic
   - `## Common Mistakes` — mistake/symptom/fix table
   - `## Interview Talking Points` — Q&A format with example answers
   - `## Official Exam Alignment` — certification mapping tables
   - `## Official Learning Resources` — Now Learning + documentation links

7. **Commit and Push**
   - Commit to `main`
   - Verify GitHub Actions Pages deploy is green

## Pitfalls

- **Exam weight drift**: Certification blueprints update with releases. Always verify the current KB article before citing weights.
- **Third-party study guides**: Do not cite non-official sources. Use only `learning.servicenow.com` KB articles.
- **Missing exam guidance**: Every alignment section must include the statement that questions are based on official training materials.
- **Diagram over-complexity**: Keep Mermaid diagrams simple (5-8 nodes max). Complex diagrams fail to render cleanly on mobile.
- **Hardcoded choice values**: Do not hardcode state/priority values in scripts; reference by display value or sys_id.

## Official Certification References

| Certification | KB Article | Key Domains |
|---------------|------------|-------------|
| CSA | KB0011554 (updated Jan 2026) | Platform overview 7%, Instance config 10%, Collaboration 20%, Self-service 20%, Database mgmt 30%, Data migration 13% |
| CAD | KB0011498 | App design 20%, App UI 20%, Security 20%, Automation 20%, External data 10%, App mgmt 10% |
| CIS-ITSM | KB0011560 | Incident 25%, Problem 15%, Change 25%, Service Catalog 25%, SPM 5%, CMDB 5% |
| CIS-CSM | KB0011529 | Data model 27%, Config 38%, Case mgmt 17%, Workspace 8%, Best practices 10% |
| CIS-HAM | KB0011563 | ITAM fundamentals 20%, Data integrity 27%, Practical mgmt 30%, Ops integration 18%, Financial 5% |
| CIS-Data Foundations | KB0012913 | CI class mgmt 15%, IRE 25%, Govern 35%, Insight 15% |
| CIS-Discovery | KB0011545 | Pattern design 35%, Discovery config 35%, CMDB 15%, Engagement readiness 15% |
| CIS-Event Management | KB0011604 | EM overview 7%, Architecture 10%, Event config 27%, Alerts 30%, Sources 16%, Metric Intelligence 10% |
| CIS-Service Mapping | KB0011558 | Pattern design 30%, Config 20%, Discovery config 15%, ML 10%, CMDB 15%, Engagement readiness 10% |