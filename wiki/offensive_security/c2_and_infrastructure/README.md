---
sensitivity: public
---

# C2 and Infrastructure

Command-and-control and the operator infrastructure that supports it, written from the defender's side: what each concept is, where it sits in MITRE ATT&CK, and above all how a blue team detects and disrupts it. This is a conceptual, taxonomy-level reference, not a build or evasion manual.

| Article | What it covers |
|---|---|
| [command_and_control_concepts](command_and_control_concepts.md) | The operator-and-implant model, where C2 sits in ATT&CK (TA0011 and TA0042), and why the channel is the defender's best opportunity |
| [c2_frameworks](c2_frameworks.md) | What a C2 framework is, the shape they share, a purpose-level landscape, and the detection each kind invites (JARM, default profiles, traffic analysis) |
| [beacons_and_implant_comms](beacons_and_implant_comms.md) | Callback cadence, jitter, protocol choice, encryption and encoding, fallback — and the network-defender signal each leaves |
| [redirectors](redirectors.md) | Intermediary hosts in front of C2, the dumb-pipe/filtering distinction, serverless variants, and how defenders fingerprint them |
| [domain_fronting_and_cdn](domain_fronting_and_cdn.md) | The SNI/Host trick, why a shared CDN enables it, the post-2018 enforcement, and detection via inspection and certificate transparency |
| [infrastructure_automation](infrastructure_automation.md) | Why operators script disposable infrastructure, where it maps in Resource Development, and how consistency becomes a fingerprint |
| [c2_opsec](c2_opsec.md) | Operator-infrastructure opsec framed around what gives it away to defenders, and the defensive move each tell invites |
| [staging_and_delivery_servers](staging_and_delivery_servers.md) | Payload-hosting infrastructure (Stage Capabilities, Ingress Tool Transfer) and how defenders catch the download |
