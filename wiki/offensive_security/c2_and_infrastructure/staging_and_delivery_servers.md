---
title: Staging and Delivery Servers
summary: "The payload-hosting side of operator infrastructure — where staged tools and payloads live so an implant can fetch them — mapped to MITRE ATT&CK Stage Capabilities and Ingress Tool Transfer, and how defenders catch the download."
sensitivity: public
skills:
  - ../../../skills/offensive_security/c2_and_infrastructure/deploy_redirector/SKILL.md
external: []
last_verified: 2026-12-12
---

# Staging and Delivery Servers

> **In short:** A staging or delivery server is where an operator parks payloads and tools so a foothold can pull them down. MITRE ATT&CK splits this into the operator-side act of putting capabilities in place (Stage Capabilities, T1608) and the on-target act of pulling them in (Ingress Tool Transfer, T1105). The server can be a dedicated host, a cloud bucket, or a legitimate web service. Defenders catch it at the moment of download: a host fetching an executable from an unusual place, with a tell-tale user-agent or a known-bad URL, and the file landing and running shortly after.

Delivery is the hinge between infrastructure and action. The implant has to get its real tooling from somewhere, and that somewhere is a server the operator controls or a service they abuse. It is a distinct concern from C2 tasking: a beacon channel is tuned to be quiet and continuous, while a delivery fetch is a single, larger transfer — and that difference is exactly what a defender keys on.

## Where it sits in ATT&CK

- **Stage Capabilities (T1608)** is the operator-side setup: taking developed or obtained capabilities and staging "them on infrastructure under their control," which "may also be staged on web services, such as GitHub or Pastebin, or on Platform-as-a-Service (PaaS) offerings."[^t1608] Its **Upload Malware** sub-technique (T1608.001) is the specific case of placing a payload on "an Internet accessible web server" to enable later transfer.[^t1608upload]
- **Ingress Tool Transfer (T1105)** is the on-target side: transferring "tools or other files from an external system into a compromised environment," over the C2 channel or "alternate protocols such as ftp."[^t1105] ATT&CK lists the usual living-off-the-land fetchers — `certutil`, `curl`, `wget`, PowerShell download methods — which is where host-based detection lives.[^t1105]
- **Web Service (T1102)** overlaps when the staging host is a legitimate platform: using a popular service "makes it easier for adversaries to hide in expected noise," with provider SSL/TLS giving "an added level of protection."[^t1102]

## The tool, by purpose

Operators often want a purpose-built file host with authenticated or obfuscated URLs rather than an open directory. One such payload-hosting server — referred to here by purpose only — serves files over HTTP/S with access controls so a payload link is not trivially enumerable or scannable. The maintainer's course materials include a `base-pwndrop` configuration that provisions this kind of payload-hosting server as part of the engagement infrastructure.[^basepwndrop] The point of an access-controlled host is to keep a staged payload from being discovered by the same internet scanning that finds C2 servers ([c2 opsec](c2_opsec.md)) — a defender or researcher who guesses the host should not be able to pull the payload and analyse it.

The infrastructure-as-code pattern that stands such a host up and tears it down, and the redirector that can front it, are covered in [infrastructure automation](infrastructure_automation.md) and [redirectors](redirectors.md).

## How defenders catch the download

- **Fetch anomaly.** A workstation downloading an executable or script from a host it has never contacted — especially a raw IP, a fresh domain, or a cloud bucket — is a strong signal, more so than steady beacon traffic because the transfer is a discrete, larger event.
- **Living-off-the-land telemetry.** Because transfers use `certutil`, `curl`, `wget`, `bitsadmin` or PowerShell download cmdlets,[^t1105] endpoint logging of those tools invoking network downloads is a direct detection — the command line is the evidence.
- **File-then-execute sequence.** A file written to disk and executed within seconds, or a download immediately followed by a new process, is the behavioral chain defenders alert on.
- **Web-service egress baselining.** When staging rides a legitimate service (a code-hosting or paste site, as `AgentSmith` does for results[^agentsmith]), the detection is not the service but the *deviation*: this host has never used it, or uses it at an unusual time or volume.
- **Payload retrieval by the defender.** If the host is an open directory, a responder can simply download the payload and analyse it — which is the whole reason access-controlled staging exists, and the reason an engagement should record whether the client could have retrieved the sample.

The engagement value is to document, for each delivery, where the payload was hosted, how it was fetched, what command line did the fetching, and whether the client's telemetry would have shown the download-and-run chain.

## Further reading

- MITRE ATT&CK, *Stage Capabilities* (T1608) and *Ingress Tool Transfer* (T1105): the two sides of delivery.
- [Redirectors](redirectors.md): fronting a delivery host so its real address stays hidden.

## References

[^t1608]: MITRE, *Stage Capabilities*, MITRE ATT&CK, T1608. https://attack.mitre.org/techniques/T1608/ (accessed 2026-12-12).
[^t1608upload]: MITRE, *Stage Capabilities: Upload Malware*, MITRE ATT&CK, T1608.001. https://attack.mitre.org/techniques/T1608/001/ (accessed 2026-12-12).
[^t1105]: MITRE, *Ingress Tool Transfer*, MITRE ATT&CK, T1105. https://attack.mitre.org/techniques/T1105/ (accessed 2026-12-12).
[^t1102]: MITRE, *Web Service*, MITRE ATT&CK, T1102. https://attack.mitre.org/techniques/T1102/ (accessed 2026-12-12).
[^basepwndrop]: 3ndG4me, *Offensive-Security-Engineering*, GitHub, folder `base-pwndrop` (payload-hosting server configuration). https://github.com/3ndG4me/Offensive-Security-Engineering (accessed 2026-12-12).
[^agentsmith]: 3ndG4me, *AgentSmith* ("Golang C2 Agent PoC utilizing web and social media paltforms to issue command and control and pasting results to PasteBin"), GitHub (repository description). https://github.com/3ndG4me/AgentSmith (accessed 2026-12-12).
