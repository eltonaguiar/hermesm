---
name: salesforce-training-content
description: Create ELI5 Salesforce training pages.
version: 1.0.0
author: opencode
license: MIT
tags: [salesforce, training, interview-prep]
related_skills: []
---

# Salesforce Training Content

## When to Use
Create Salesforce training materials for interview prep in ELI5 format.

## Procedure
1. Use consistent page structure: Purpose, Contents, topic sections, Collapsible Labs, Key Tables, Common Mistakes, Interview Talking Points, Official Learning Resources.
2. ELI5 format: assume zero prior knowledge, use analogies, explain acronyms, include breadcrumb paths.
3. Page types: Crash Course, Navigation & Breadcrumbs, Labs & Design, User Management & Data.
4. Wire navigation: Salesforce section on index page, back links on each page, keep tracks separate.
5. Add TTS panel: Every page gets the text-to-speech control panel (play/pause/stop, voice/speed/volume, section quick-nav, click-to-jump, abort). TTS is wired into `_layouts/default.html` so it appears site-wide.
6. Official resources: Trailhead, developer.salesforce.com, Salesforce YouTube, Workbench, Salesforce CLI.
7. Commit to main, verify GitHub Actions Pages deploy.

## Pitfalls
- Labs must use real integrations (Teams webhooks, Salesforce OAuth), never Postman or mocks.
- Mention Salesforce governor limits in Apex labs.
- Emphasize with sharing / without sharing keywords.
- No company names or role titles in content.
- TTS section quick-nav extracts h1-h6 headings; keep heading text short and descriptive for readable dropdown options.

## Lab Template
Goal, Prerequisites, Steps, Verify, What you learned.

## Code Examples
- Apex: Include test class (≥75% coverage).
- LWC: Include component.js, component.html, component.js-meta.xml.
- REST callout: Use Named Credentials, Remote Site Settings as fallback.