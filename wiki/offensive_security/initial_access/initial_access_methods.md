---
title: Initial Access Methods
summary: What initial access covers, where it sits between reconnaissance and command and control, and which article covers which entry vector.
sensitivity: public
skills: []
external:
  - path: ../../../skills/offensive_security/social_engineering/README.md
    by: author
    summary: The human-delivery side of phishing and pretexting that most initial-access vectors ride on; initial_access covers the payload and infrastructure, social_engineering covers the lure and the person.
  - path: ../recon/README.md
    by: author
    summary: Recon supplies the target list, hostnames, exposed services and accounts that initial access then uses to pick a vector.
  - path: ../exploitation/README.md
    by: author
    summary: Where a public-facing weakness found in recon becomes a working exploit; initial_access covers using that access, exploitation covers building it.
  - path: ../credentials/README.md
    by: author
    summary: Where credentials are obtained (spraying, cracking, dumping); initial_access covers using an already-obtained or already-valid credential to get in.
last_verified: 2026-12-12
---

# Initial Access Methods

> **In short:** Initial access is the tactic between reconnaissance and everything that follows it: turning what recon found (people, hostnames, exposed services, exposed Wi-Fi) into a first foothold inside the target's environment. MITRE ATT&CK groups eleven techniques under it, from phishing to exploiting a public-facing application to simply using a valid account.[^ta0001] This article is the map; each other article in this subdomain covers one vector in depth.

An engagement's recon phase produces a list of candidates: email addresses, exposed login portals, unpatched services, a signal from a Wi-Fi survey, a leaked or guessed credential. Initial access is the step that turns one of those candidates into actual code execution or an actual logged-in session on a system the team didn't control a moment before. MITRE ATT&CK's own description of the tactic: "Initial Access consists of techniques that use various entry vectors to gain their initial foothold within a network. Techniques used to gain a foothold include targeted spearphishing and exploiting weaknesses on public-facing web servers. Footholds gained through initial access may allow for continued access, like valid accounts and use of external remote services, or may be limited-use due to changing passwords."[^ta0001]

## Where it sits in the lifecycle

- **Before it: recon.** [recon](../recon/README.md) supplies what initial access needs to pick a vector — a target's email format and staff list for phishing, an exposed service's version for exploitation, a Wi-Fi SSID in range for a rogue access point.
- **After it: everything downstream assumes a foothold exists.** A successful initial-access action either lands a payload that needs to call out ([payload_handoff_to_c2](payload_handoff_to_c2.md), handed to the *c2_and_infrastructure* subdomain once it lands) or lands a session the operator uses directly (a valid account, a captured credential), which then feeds the *post_exploitation* subdomain once it lands.
- **Runs inside the same gate as every other action:** [work_within_scope](../../../skills/offensive_security/methodology/work_within_scope/SKILL.md). Nothing in this subdomain is performed outside a written scope and rules of engagement.

## The vectors this subdomain covers

| Vector | MITRE ATT&CK technique | Covered in |
|---|---|---|
| Malicious attachment or link delivered by email, with the payload and page it drops | Phishing, T1566 and sub-techniques[^t1566] | [phishing_payloads_and_delivery](phishing_payloads_and_delivery.md), paired with [social_engineering](../social_engineering/README.md) for the lure itself |
| A document that executes code when opened | User Execution: Malicious File, T1204.002; Exploitation for Client Execution, T1203; Template Injection, T1221[^t1204-002][^t1203][^t1221] | [malicious_documents](malicious_documents.md) |
| A weakness in an internet-facing host or service | Exploit Public-Facing Application, T1190; External Remote Services, T1133[^t1190][^t1133] | [exploiting_external_services](exploiting_external_services.md), handed to the *exploitation* subdomain for the technical weaponization |
| A credential that's already valid, rather than one obtained by attacking the login itself | Valid Accounts, T1078 and sub-techniques[^t1078] | [valid_accounts_and_credential_access](valid_accounts_and_credential_access.md), handed to the *credentials* subdomain for how the credential was obtained |
| Connecting to, or impersonating, a Wi-Fi network | Wi-Fi Networks, T1669[^t1669] | [rogue_wifi_and_captive_portals](rogue_wifi_and_captive_portals.md) |
| Getting a landed payload talking to the operator | (hands off to Command and Control, the next tactic)[^ta0011] | [payload_handoff_to_c2](payload_handoff_to_c2.md) |

Two vectors in ATT&CK's eleven — hardware additions and supply-chain compromise — sit closer to physical and engineering tradecraft respectively and aren't duplicated here; see [physical](../physical/README.md) for device drops.

## Social engineering is a separate subdomain

Email, voice and in-person pretexting are **people** tradecraft: who the target trusts, what story gets them to click, how a persona is built and sustained. That lives entirely in [social_engineering](../social_engineering/README.md). This subdomain is the **technology** side of the same campaigns: the landing page the link points to, the document that gets attached, the service that gets exploited once a link or attachment lands, and the Wi-Fi infrastructure a target device might connect to. A phishing campaign's pretext comes from social_engineering; its payload and delivery infrastructure come from here.

## References

[^ta0001]: MITRE ATT&CK, *Initial Access*, Tactic TA0001, Enterprise. https://attack.mitre.org/tactics/TA0001/ (accessed 2026-12-12).
[^t1566]: MITRE ATT&CK, *Phishing*, Technique T1566, Enterprise. https://attack.mitre.org/techniques/T1566/ (accessed 2026-12-12).
[^t1204-002]: MITRE ATT&CK, *User Execution: Malicious File*, Sub-technique T1204.002, Enterprise. https://attack.mitre.org/techniques/T1204/002/ (accessed 2026-12-12).
[^t1203]: MITRE ATT&CK, *Exploitation for Client Execution*, Technique T1203, Enterprise. https://attack.mitre.org/techniques/T1203/ (accessed 2026-12-12).
[^t1221]: MITRE ATT&CK, *Template Injection*, Technique T1221, Enterprise. https://attack.mitre.org/techniques/T1221/ (accessed 2026-12-12).
[^t1190]: MITRE ATT&CK, *Exploit Public-Facing Application*, Technique T1190, Enterprise. https://attack.mitre.org/techniques/T1190/ (accessed 2026-12-12).
[^t1133]: MITRE ATT&CK, *External Remote Services*, Technique T1133, Enterprise. https://attack.mitre.org/techniques/T1133/ (accessed 2026-12-12).
[^t1078]: MITRE ATT&CK, *Valid Accounts*, Technique T1078, Enterprise. https://attack.mitre.org/techniques/T1078/ (accessed 2026-12-12).
[^t1669]: MITRE ATT&CK, *Wi-Fi Networks*, Technique T1669, Enterprise. https://attack.mitre.org/techniques/T1669/ (accessed 2026-12-12).
[^ta0011]: MITRE ATT&CK, *Command and Control*, Tactic TA0011, Enterprise. https://attack.mitre.org/tactics/TA0011/ (accessed 2026-12-12).
