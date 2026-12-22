---
title: Payload Handoff to C2
summary: What has to happen for a landed payload to become a controllable implant — a first check-in, blending into normal traffic, and the point where initial access ends and command and control begins.
sensitivity: public
skills:
  - ../../../skills/offensive_security/initial_access/deliver_payload/SKILL.md
external: []
last_verified: 2026-12-12
---

# Payload Handoff to C2

> **In short:** Initial access ends the moment code actually runs on the target — a document's macro fires, an exploit lands, a captive portal's form submits. Whatever runs next has to reach back to the operator before any of that access is worth anything. MITRE ATT&CK puts that reaching-back under its own tactic, Command and Control, and its baseline technique is to make the traffic look like something the network already expects.[^ta0011][^t1071]

## Where the boundary actually is

Every technique this subdomain covers ends at the same point: a payload is now running, or a session now exists, on a system the operator didn't control a moment before ([initial_access_methods](initial_access_methods.md)). What happens immediately after splits in two:

- **The access is already a usable session** — a valid-account login ([valid_accounts_and_credential_access](valid_accounts_and_credential_access.md)), a reached remote-access service ([exploiting_external_services](exploiting_external_services.md)). Nothing needs to call home; the operator is already connected.
- **The access is code running inside the target**, with no connection back yet — a macro that just fired, an exploit that just landed, a captive-portal page's script that just executed. This is the case that needs a handoff.

## What the handoff has to do

ATT&CK frames the whole next tactic around this exact moment: "The adversary is trying to communicate with compromised systems to control them... Adversaries commonly attempt to mimic normal, expected traffic to avoid detection."[^ta0011] The baseline approach to that mimicry is Application Layer Protocol: "Adversaries may communicate using OSI application layer protocols to avoid detection/network filtering by blending in with existing traffic. Commands to the remote system, and often the results of those commands, will be embedded within the protocol traffic between the client and server."[^t1071] ATT&CK lists the common carriers — web, file transfer, mail, DNS, publish/subscribe protocols — and notes that internal, lateral connections (proxy to pivot node, for instance) commonly ride SMB, SSH or RDP instead.[^t1071]

What a payload needs to carry out that first check-in, concretely, is small by design: where to reach the operator's infrastructure, how to authenticate that it's really talking to that infrastructure and not a sinkhole or a defender's decoy, and how to encode its traffic so it passes for the protocol it's pretending to be. Building that logic into a payload — the implant side of this handoff — is the *offensive_development* subdomain's work; standing up the infrastructure it calls into (a C2 framework, a redirector, domain fronting) is the *c2_and_infrastructure* subdomain's work, with the maintainer's own `lupo` and `sliver` C2 frameworks as first-class examples once that subdomain lands in this knowledgebase.

## What this subdomain still owns

Everything up to and including making that first connection attempt happen — getting the payload to run at all — is this subdomain's job, and it's done once the attempt fires. Whether the attempt succeeds, what protocol it rides, how it's concealed in transit, and how the resulting beacon is operated are all downstream of the handoff and belong to C2 and infrastructure, not to initial access.

## References

[^ta0011]: MITRE ATT&CK, *Command and Control*, Tactic TA0011, Enterprise. https://attack.mitre.org/tactics/TA0011/ (accessed 2026-12-12).
[^t1071]: MITRE ATT&CK, *Application Layer Protocol*, Technique T1071, Enterprise. https://attack.mitre.org/techniques/T1071/ (accessed 2026-12-12).
