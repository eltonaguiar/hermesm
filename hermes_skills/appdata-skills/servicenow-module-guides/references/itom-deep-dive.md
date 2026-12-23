# ITOM module guide — deep-dive content pattern

Use when expanding `docs/modules/itom/itom-guide.md` (or any ITOM/Discovery guide) with end-to-end, "based-in-reality" material. The user expects official-doc-grounded content, not generic filler, and specific numeric answers to sizing/upgrade questions.

## Required sections to add (in order)

Add these before the `## Quiz` section and list them in the manual `## Contents` TOC:

1. **End-to-End ITOM Design (Real-World)** — layered stack table (Discovery / CMDB / Service Mapping / Event Management / ITOM Health / MID Server), reference topology: one MID per network segment, one per cloud region, load-balanced clusters, dedicated MID per purpose, staggered schedules. Include the sizing data point: a cluster of 4 MID Servers (4 vCPU @ 2 GHz+, 32 GB RAM, 80–100 GB disk, 25–100 threads @ ~0.5 GB/thread) discovers ~5,000 servers in < 2 hours.
2. **MID Server Configuration & Tuning** — `threads.max` (default 25 → 50–100), JVM heap (default 1 GB, set in `wrapper-override.conf`), keep CPU/mem ~80% at peak, Windows MID handles Win+Unix, one MID per host in prod, install folder with no spaces, capabilities, load-balanced > failover, MID Server estimator spreadsheet.
3. **Discovery Debugging — Every Potential Problem** — 8-step runbook: MID health → ECC Queue states (ready/processing/processed/error) → port tests (135 WMI, 22 SSH, 443 vCenter, 5989 WBEM, 161/UDP SNMP, 389 LDAP) → credentials → `mid.log.level=debug` + grab MID logs → Discovery Status per phase → patterns → CMDB write/coalesce. Include the error-message table (No WMI connection, No sensor defined, Probe not found, Payload size exceeded, SSH errors, Command timeout).
4. **Cloud Discovery** — AWS/Azure/GCP/Oracle/IBM; account + credential setup (IAM roles / workload identity over long-lived keys); regions + resource types; read-only; failure table (empty inventory, throttling, access denied, private subnet, SG/NACL).
5. **CMDB Relationships — How CIs Connect** — method table (OOB relationships, CI Relationship Rules, Service Mapping, manual, federation). **Answer the standing question explicitly: yes, always start with OOB connection/relationship types**; only create custom types when OOB cannot express the dependency, and document each.
6. **CMDB Class Gaps — Store Apps to Consider** — gap → store-search-term table (network, mainframe/zOS, storage/SAN, Kubernetes, containers, multi-cloud, SaaS) + evaluation criteria (certification, support, pricing, extends-vs-forks OOB, feeds CMDB Health).
7. **Upgrade Strategy & Instance Strategy** — when to upgrade; **upgrade order: Dev first → Test/QA/UAT → Prod** (never prod first); clone order (push up the stack, freeze Dev, re-check MID credentials post-clone); **minimum 3 instances (Dev/Test/Prod)**, 4 common with UAT/Sandbox. Answer "how many instances at minimum" as a table.
8. **Integration & Credential Hygiene** — dedicated least-privilege integration user (never a personal admin), encrypted secret storage (ServiceNow encrypted fields, cloud secret managers, env vars), rotation/revocation, inventory of every external credential.

## Authoritative sources to ground the content

- Discovery troubleshooting: `servicenow.com/docs` Discovery troubleshooting — MID logs (`mid.log.level=debug`, `agent0.log.0`, `wrapper.txt`), ping/telnet port tests, ECC Queue states, run-on-different-MID test.
- MID Server sizing/load balancing: ServiceNow "MID Server sizing" / "MID Server selection" docs — threads, memory, clusters of 4, load-balanced vs failover, 5k servers < 2h benchmark.
- Instance strategy: ServiceNow "instance strategy" / upgrade docs — Dev→Test→Prod order, clone-up flow, minimum instance count.

## Hard rules

- Every chapter gets 3+ Mermaid diagrams per the module-guide standard (quote labels containing `(`, `)`, `:`, `/`, `<br/>`).
- Answer every specific number the user asked for (instances, threads, ports, cluster size) as a table or explicit value — do not hedge with "depends".
- Do not print or commit anything from `dbpasses.txt`; research with public docs. The user permits using the credential file for research, but secrets must never reach a commit, page, or chat.
- Verify the live page after push with the deploy-run API (see SKILL.md §6) before declaring done.
