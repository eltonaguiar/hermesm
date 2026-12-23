# MID Server & Discovery — verified facts and operational anchors

Distilled from official ServiceNow docs/community/KB. Confirm against the target release before publishing. Use when writing ITOM/MID/Discovery guide content.

## MID Server host OS and sizing

- Supported host OS: **Windows Server 2012/2016/2019/2022/2025**; supported **Linux** (RHEL, Ubuntu, CentOS, SUSE, etc.). 64-bit only — 32-bit MID Servers no longer supported. (Legacy Solaris/HP-UX historically.)
- **macOS is NOT a supported MID Server host.**
- **Host OS is a COVERAGE decision, not a preference — get the direction right.** A **Windows** MID can
discover everything: Windows via WMI/WinRM, plus Linux/UNIX and network devices via SSH/SNMP. A **Linux**
MID **cannot run WMI probes at all**, so a Linux-only deployment silently excludes Windows discovery.
Linux MIDs are fully supported and are the better choice for large UNIX-heavy fleets (lower overhead,
easier automation) — but "default to Linux" is wrong advice for breadth, and "Windows only when strictly
required for WMI" inverts the trade-off. Windows MIDs are the common default in practice for exactly this
reason.
- **WMI is domain-bound — this drives zone architecture more than anything else.** A Windows MID
authenticates WMI with its own host's domain credentials, so it **can only WMI-scan the domain it is
joined to**. Multi-domain means **one Windows MID per domain**, and the SSH/SNMP work must run as a
**separate functionality** ("All except Windows (no WMI)") because the WMI functionality's `win_domain`
criteria lock the whole behaviour to one domain. Never promise one MID covering two AD domains.
- **One MID Server per host in production.** Reasons: resource contention (probe-heavy, bursty jobs; a sibling's GC pauses/thread spikes starve the other), scheduling collisions (independent schedules fire heavy jobs simultaneously), maintenance windows (a reboot hits every MID on the host), failure isolation (a memory leak/CPU peg hits co-located agents), log clarity (`agent0.log.0`/`wrapper.txt`/ECC entries mix), capacity planning (estimator sizes per-MID). Relax only in non-prod, with separate folder/service account/port range.
- **VMs are supported** explicitly ("including virtual machines and 64-bit systems") — the standard deployment model. Size the VM like a physical host.
- **Minimum hardware:** quad-core 2+ GHz (one MID @ 25 threads); RAM 8 GB (prod commonly 16 GB); disk 40 GB; JRE 17.0.10 min / 21.0.7 recommended. JVM heap default 1 GB — raise in `wrapper-override.conf` (2–4 GB recommended). Keep CPU/RAM at ≤80% at peak.

## MID Server parameters that actually exist

Official *MID Server parameters* reference. Parameters apply only after the **service restarts**, and rank *below* MID Server properties.

| Parameter | Default | Notes |
|---|---|---|
| `threads.max` | 25 | Standard worker pool (the probes). Settable to **200**, but a Windows MID spends a PowerShell process per thread — 50 threads can saturate 4 cores |
| `threads.interactive.max` | 10 | Interactive pool: system commands, heartbeats |
| `threads.expedited.max` | 20 | Expedited pool: between standard and interactive |
| `mid.log.level` | `info` | `debug`/`info`/`warn`/`error`, case-insensitive; reset after troubleshooting |
| `mid.ssh.debug` | false | SNCSSH/J2SSH only; Maverick needs `mid.log.level = debug,com.maverick=debug` |

**Do not repeat these invented names** that circulate in study guides: `mid.server.max_concurrent_jobs`, `mid.server.max_threads`, `mid.server.timeout`, `mid.discover.max_concurrent_devices`, `mid.discovery.threads`. There is no per-MID "max concurrent discovery jobs" parameter — concurrency comes from the three thread pools plus how many schedules/clusters target the MID. Also: **capabilities only select MIDs; clusters do the balancing** (MID Server Cluster Management business rule), and a hardware LB in front of agents balances nothing because Discovery traffic is outbound.
- **Network:** outbound HTTPS 443 to the instance; reachability to target ports (WMI 135+, SSH 22, SNMP 161/UDP, vCenter 443, WBEM 5989, LDAP 389). Proxy supported (Basic Auth). The MID **polls** the instance — no inbound connection required.
- **Windows 10 / 11: unsupported.** Only Windows Server is supported. The `.msi` refuses Windows 10/11 ("minimum OS version: Windows Server 12 or greater"); a manual ZIP install is possible but unsupported. A desktop OS is not a server product and has no support path — provision a Windows Server VM instead.

## Mac (macOS) as a discovery TARGET (never a MID host)

- Supported over **SSH (port 22)**, same as Unix/Linux. Enable **Remote Login** on the Mac; no special privileges for base classification.
- Data via `uname`, `system_profiler`, `ps`, `lsof`, `ifconfig`: OS/version, serial, CPU, RAM, disks, NICs, processes.
- Classification: Mac **workstations** → `cmdb_ci_computer`; Mac **servers** (OS X Server) → `cmdb_ci_osx_server`; manufacturer assumed Apple.
- Large Mac fleets: prefer **Agent Client Collector (ACC)** — supports macOS Catalina/Big Sur/Monterey/Ventura, x86_64 + Apple Silicon; ACC-M/ACC-L server-only. MID does not validate SSH host keys → prefer key/cert auth.

## MID Server load balancing = MID Server CLUSTERS (not a hardware LB)

- Discovery is outbound; you balance **jobs across agents** via clusters, table `ecc_agent_cluster`. A hardware load balancer in front of MIDs is not the mechanism.
- **A MID may belong to only ONE load-balancing cluster** — being in multiple LB clusters causes Discovery authentication/timeout errors (KB0997595). Most common misconfiguration.
- Members must share similar hardware/config and the required capability.
- Setup: **MID Server → Clusters → New** → type = **Load balancing** (vs *Failover*: fixed order, no load share) → save; set each MID's **Cluster** field (`cluster_id`); point **Discovery Schedules** at the cluster (the MID Server field accepts the cluster); use **Discovery behaviors** (`c_DiscoveryBehaviors`) for per-segment MIDs.
- Verify: **MID Server → Dashboards → MID Server Health** — all Up/Validated, same version, jobs spread across members.
- **Documented cluster prerequisite (official docs, "Configure a MID Server cluster"):** every member must have the **same Supported Applications, IP Ranges, and Capabilities**; a MID must not belong to more than one cluster.
- **Keep LDAP, export sets, and JDBC data sources OFF clusters** — official docs direct these to dedicated, non-clustered MIDs. On failover the surviving member restarts the ECC job from the beginning, which can duplicate rows. Also: if every member of a cluster is down, the discovery is **cancelled** (so a cluster is an HA floor, not a guarantee).

## Placement: zones vs subnets (the recurring misreading)

- **One cluster (2+) per network zone / security boundary, never one MID per subnet.** Zones are defined by routing + firewall rules (DC core, DMZ, cloud VPC/VNet, restricted segment). Routed internal subnets share a zone cluster.
- The per-subnet mistake usually comes from confusing **MID Server IP range auto-assignment** (a *selection* feature: assign a qualified MID to a subnet by that subnet's IP range) with a deployment mandate. One cluster covering a zone's ranges satisfies selection just as well.
- Cost of 1-per-subnet: no HA (patching kills the subnet's ITOM), workload contention (scan starves integrations/events), dozens of small VMs to patch/monitor, and per-host IP range/capability drift.
- Exception: an air-gapped or unroutable subnet gets a standalone MID — pair it with a second node if the assets are business-critical.

## Capacity math

- Measure **R = targets/hour per MID** on a representative pilot; **MIDs = ceil(TotalTargets / (R × WindowHours) / Utilisation)**, plan at **0.60–0.70** utilisation.
  Example: 20,000 targets, R=1,000/hr, 8h → 2.5 raw ÷ 0.65 ≈ 4 MIDs.
- `threads.max` (config.xml) caps concurrent probes; default **25**; continuous discovery at 25 threads → start at **8 CPU cores**.
- Per-MID threads = `(TotalTargets / WindowSeconds × AvgProbesPerTarget) / NumMIDs`.

## Monitoring / go-no-go thresholds

- CPU **<90% avg / <95% peak** (frequent discovery: <70%/<90%); memory **<80% of RAM** and **<80% of max JVM heap**; **ECC queue clears between runs**; discovery duration stable run-over-run.
- Reports/panels: **MID Server Health dashboard** (Mean CPU used %, Max memory used %, Pending/Processing jobs; Performance tab 30-day trend; *Avg Percentage of CPU Used* / *Max Memory Used* reports); **ECC Queue** (rising `ready` without matching `processing`/`processed` = bottleneck); **Discovery → Status**; **Statistics (3 hours)** related list; **MID Server Resource Threshold Alerts** (default **DISABLED** — enable; samples every 10 min; breaches → `ecc_agent_issue`); **Application Insights → Overview** ECC graphs.
- **Pilot on ~20–50 representative targets first** (span every OS/protocol), extrapolate with the formula, then scale in stages (10→25→50→100%), re-checking the dashboard each stage. Never run the full batch cold on an unvalidated cluster — it produces timeouts, partial CIs, and an ECC backlog that is hard to diagnose.

## Discovery debugging order (top-down, change one thing at a time)

1. MID health: status **Up**, version matches instance; check the **ECC Queue** states (ready → processing → processed, or **error**).
2. Network: test the actual **service port** **on the MID host, toward the target** (a manual out-of-band check — nothing is entered into ServiceNow; the MID's own Shazzam does this during discovery, you do it first to isolate network from credentials/patterns). `Test-NetConnection <ip> -Port 135` (Windows) / `nc -zv <ip> 135` (Linux), 22 SSH, 443 vCenter, 5989 WBEM, 161 SNMP, 389 LDAP. **WMI needs 135 PLUS the dynamic RPC range** — opening 135 alone still breaks WMI. `Test-NetConnection` is TCP-only, so use `snmpwalk` for UDP 161. Ping alone proves only L3.
3. Credentials: test the protocol outside ServiceNow (RDP for Windows, `gwmi` for WMI, `snmpwalk` for SNMP).
4. Debug logs: set `mid.log.level = debug` (MID → Servers → Configuration Parameters), reproduce, then reset to `info`; read `agent0.log.0`, `wrapper.txt`; presence of `agent0.log.0.lck` confirms the MID is running.
5. Discovery Status history: read Errors/Warnings per phase (Shazzam, Horizontal, Vertical). Common: `No WMI connection`, `No sensor defined`, `Probe not found`, `Payload size exceeded`, SSH errors, command timeout.
6. Patterns: Active + includes the target CI class; run in Pattern Designer Debug mode.
7. CMDB write: ACL on `cmdb_ci`; duplicates = missing coalesce (serial/MAC/UUID).

## MID Server versions & instance upgrades

- MID Servers carry their **own version**, independent of the instance (see the **Version** column on **MID Server → Servers**, table `ecc_agent`). MID and instance share Glide Java code; a mismatch breaks validation, command processing, returned data, and keychain/encryption APIs.
- **Auto-upgrade is the default:** at the end of every instance upgrade, a MID whose version no longer matches the instance downloads the new package from **install.service-now.com**, replaces files in place, and restarts. You normally do **not** patch MIDs by hand.
- Auto-upgrade **silently fails** when the MID cannot reach `install.service-now.com:443` (air-gapped/proxy-locked) — the MID stays behind and then fails discovery. After any upgrade, **verify every MID's version matches and Validated = yes; do not run discovery against a mismatched MID.**
- Manual path (no internet): stop service, back up `config.xml` / `wrapper-override.conf`, extract the new `mid.zip` over the install, restart, re-validate.

## Cloud Discovery vs Service Graph Connector (AWS example)

| | Cloud Discovery (pattern-based) | Service Graph Connector (SGC) |
|---|---|---|
| Category | ITOM Discovery | CMDB integration (Store app) |
| Mechanism | Discovery patterns/probes via **MID Server** calling cloud APIs | Connector framework calls cloud APIs directly; **no MID** in default path (optional for proxy) |
| Depth | Host-level OS/app detail; feeds **Service Mapping**, Event Management | Broad **service + relationship** coverage, CMDB-first, curated CSDM mappings |
| Governance | Discovery data source | SGC data source through **IRE** |
| Use when | Operational ITOM, Service Mapping, alert correlation | Governed, scalable CMDB population from a cloud-first estate |

- They overlap heavily; running **both without aligned IRE rules creates duplicate CIs**. Align identification rules or split by purpose (SGC for inventory/CMDB truth, Cloud Discovery for Service Mapping hosts).

## IRE identification ("coalesce") — priority entries vs AND

- An identification rule = one CI identifier + **one or more identifier entries, each with its own priority**; IRE tries them **in priority order**. This is what people still call "coalesce."
- **Multiple attributes in ONE entry = AND** (all must match) — not a fallback.
- **Fallback chain ("serial, else name") = separate entries with priority**: Entry 1 serial (priority 10), Entry 2 name (priority 20). Falls through when the higher-priority attribute is **absent/insufficient** — a present serial that matches nothing creates a new CI rather than falling through (usually correct; serial is authoritative).
- Prefer strong/stable/unique attributes (serial, UUID, MAC) high; **name only as fallback**. Independent identifiers for top-level CIs; dependent (e.g. MAC + parent server) for child CIs. Reconcile ≠ identify. Check the effective inherited rule for the class.

## Pattern Debug Mode (what it does / shows / how)

- Runs the pattern against **one target**, step by step, no CMDB write; returns each step's raw command output and parsed variables; the only way to see the **final step's** output.
- Open the pattern **from Pattern Designer** (not the list view) → **Debug Mode**. Horizontal/infrastructure: enter **PID + IP**; top-down application patterns need an **Entry Point**.
- Shows per-step command output, assigned variables, and the step that returns **empty/no match** (where the regex/parse/command fails). Fix that step and re-run.
- Gotchas: host CI **State = Absent** → debugging will not work (restore state); long patterns can **time out**; Debug Mode still needs a reachable MID + valid credential — it proves *pattern logic*, not the *network path* (test ports separately).

## Mobile devices (iOS / iPadOS / Android)

Mobile is the case where "cannot be discovered" is true of Discovery and false of the platform — say which
mechanism you mean.

| Mechanism | iOS/iPadOS | Android | Why |
|---|---|---|---|
| Discovery (agentless) | **No** | **No** | No SSH/SNMP/WMI surface; device may be asleep at scan time |
| Cloud Discovery | **No** | **No** | It targets cloud *infrastructure* APIs, not managed endpoints |
| ACC | **No** | **No** | ACC targets Windows/Linux/macOS only; no mobile target exists |
| **SGC for Jamf** | **Yes** | partial | Explicitly tracks iPhones and iPads alongside Macs |
| **SGC for Microsoft Intune** | **Yes** | **Yes** | Imports Mobile Device (Handheld Computing), Mobile Apps, Computers |

- Both land in **`cmdb_ci_handheld_computing`**, via RTE transform then IRE, on **scheduled imports** — not
  probes. Jamf mobile staging table: `sn_jamf_integrate_sg_jamf_mobile_devices`; source shows as `SG-Jamf`.
  Jamf uses the Classic API 10.x, or the Pro API when `use_jamf_mobile_pro_api` is set; delta sync via
  `is_delta_enabled_for_mobiles`; `import_managed_apps_only` decides personal-vs-managed app scope.
- **It fails quietly, in four ways:** unenrolled devices are simply absent (no fallback path exists); a
  stale check-in imports as current state with nothing marking it stale; the managed-apps property either
  hides software or floods the CMDB; and a *lookup* import going inactive silently degrades fields (the
  documented Jamf case is `Discovered Publisher` = `Unknown` because `SG-Jamf Lookup Mac Software Bundle
  Ids` was inactive) — so check the lookup jobs, not just the main one.
- **Ownership rule for the CMDB:** mobile is MDM-owned. A missing phone is an **enrollment** problem routed
  to the MDM team, not a Discovery coverage gap, and mobile must be counted **separately** in coverage
  reporting — folding phones into "hosts discovered" makes an unquantified population look covered.

## Proving coverage: zones, scan scope, and the reconciliation triangle

- **A zone is not a subnet.** Define it as *the largest set of hosts sharing one security and routing
  policy* — hosts reachable from one place without a firewall rule written specifically for that traffic.
  Boundaries are: firewall/security policy, routing domain (VRF/BGP/SD-WAN), L2 segmentation (VLAN/VXLAN),
  cloud boundary (account/VPC/VNet), trust boundary (DMZ, OT/ICS, PCI scope), and egress/proxy. Record per
  zone: name, CIDR list, boundary reason, MID cluster, credentials, protocols, owner.
- **Where to find the real zones:** ask for artefacts someone is accountable for, not a diagram — firewall
  rulebase export, IPAM (Infoblox/BlueCat), routing tables/VRFs, cloud org + VPC inventory, hypervisor
  inventory (vCenter/ESXi/Hyper-V), AD Sites & Subnets, DNS forward/reverse zones, switch CDP/LLDP + ARP,
  and the existing CMDB/SCCM/Intune/JAMF population.
- **Scan scope mechanics:** Discovery scans **IP ranges**, grouped into **range sets**, each carrying its
  own schedule, MID and credentials. Documented cautions: arbitrary ranges also scan network and broadcast
  addresses (inaccurate results — prefer host-aligned ranges); exclusions without a named owner are how
  devices stay invisible for years; a `/8` or a netmask typed `0.0.0.0` is nearly always a typo, and huge
  range counts exhaust Shazzam memory — split and sequence instead. A clean convention is one range set per
  zone per OS family (`ZONE-DMZ-linux`, `ZONE-CORP-win`).
- **Completeness cannot come from Discovery alone** — it only finds what it can reach and authenticate to.
  Reconcile three lists: **declared** (range sets), **scanned** (Shazzam responses), **independent truth**
  (IPAM leases, cloud resource inventory, hypervisor VM list, ARP, DNS). The four discrepancies and what
  they mean: declared-but-silent → firewall/credential/asleep; responded-but-unclassified → pattern or
  credential gap; **in independent truth but never discovered → a genuinely missed asset (the only metric
  that matters)**; discovered-but-absent-from-truth → shadow IT or a stale CI to retire.
- **Define coverage as `discovered ÷ independent truth`, never "the schedule ran green".** A green
  Discovery Status proves the scan completed; it says nothing about hosts that were never in a range. The
  only honest completeness test is **zero independent-truth-only hosts across three consecutive runs**.
- **Per-OS miss reasons worth documenting:** Windows → Linux-only MIDs (no WMI) or a second domain with no
  second MID, or a credential that works locally but not as the MID service account; Linux/UNIX → firewall
  between zones, key-only auth not imported, `AllowUsers` hardening; macOS → assumed unsupported (it is
  supported) or assumed to need a Mac-hosted MID (it does not), or sleeping laptops (use ACC/JAMF); cloud →
  ephemeral instances that never exist at scan time, new accounts not in scope, or assuming a VPC scan
  covers managed services; network devices → SNMP ACLs permitting only specific hosts; OT/IoT → blanket
  scanning instead of exclusions plus small Shazzam batches.

## Sources

- MID Server system requirements — `servicenow.com/docs/.../mid-server/r_MIDServerSystemRequirements.html`
- Configure a MID Server cluster — `.../mid-server/t_ConfigureAMIDServerCluster.html`
- KB0997595 (MID in only one LB cluster), KB2729323 (MID sizing for Discovery), KB0540193 (Discovery & MID resources)
- Mac (OS/X) discovery doc; MID Server resource threshold alerts doc; Discovery behaviors doc
