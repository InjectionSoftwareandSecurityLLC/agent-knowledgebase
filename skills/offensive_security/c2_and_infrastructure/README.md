---
sensitivity: public
---

# C2 and Infrastructure

Skills for standing up and operating command-and-control and operator infrastructure on an authorized engagement, each framed so the test yields detections the client can use. Every skill is gated on [work_within_scope](../methodology/work_within_scope/SKILL.md): only against systems and people you are authorized in writing to test, within the agreed scope and rules of engagement.

| Skill | Use when |
|---|---|
| [stand_up_c2](stand_up_c2/SKILL.md) | Choosing and operating a C2 framework (`lupo`, `sliver` by purpose), its listeners and beacon profile, and recording how the channel could be caught |
| [deploy_redirector](deploy_redirector/SKILL.md) | Placing an intermediary in front of C2 or a delivery server, deciding its type, and documenting its fingerprint |
| [automate_infrastructure](automate_infrastructure/SKILL.md) | Scripting disposable operator infrastructure and recording the common fingerprint it produces |
| [harden_c2_opsec](harden_c2_opsec/SKILL.md) | Understanding and documenting what the defence sees of the infrastructure, and reducing the tells |
| [design_c2_profile](design_c2_profile/SKILL.md) | Deciding how a beacon's HTTP(S) wire traffic is shaped so it blends with a chosen web app, and recording it as a signature |
| [chain_redirectors](chain_redirectors/SKILL.md) | Operating a multi-hop forwarder chain so the C2 server stays hidden and a burned front is cuttable without re-delivering to implants |

The "how" of building and running servers is engineering: see [engineering infrastructure](../../engineering/infrastructure/README.md). The wiki for this subdomain is [wiki/offensive_security/c2_and_infrastructure](../../../wiki/offensive_security/c2_and_infrastructure/README.md).
