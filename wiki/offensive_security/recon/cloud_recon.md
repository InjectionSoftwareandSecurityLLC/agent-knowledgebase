---
title: Cloud Recon
summary: Discovering which cloud services an organization runs and what its cloud storage exposes, from MITRE ATT&CK's discovery techniques.
sensitivity: public
skills:
  - ../../../skills/offensive_security/recon/map_attack_surface/SKILL.md
external: []
last_verified: 2026-12-12
---

# Cloud Recon

> **In short:** Cloud infrastructure adds two recon questions on top of the usual network ones: which cloud services and platforms is the organization actually using, and what is publicly reachable inside them — most commonly, an object storage bucket left open to the world. Both can often be answered without any credentials at all.

Most of what [DNS and domain recon](dns_and_domain_recon.md) finds in MX, CNAME, and TXT records already points at cloud and SaaS providers — that's the pre-access, OSINT-level discovery. Cloud recon continues that work either from a foothold inside the environment, or by directly probing the predictable, provider-specific namespaces cloud services use.

## Discovering which cloud services are in use

MITRE ATT&CK's Discovery tactic (not Reconnaissance — this is enumeration from a position with some access, or against a provider's own enumerable APIs) describes Cloud Service Discovery this way: an adversary may "attempt to enumerate the cloud services running on a system after gaining access," and notes the scope varies a great deal by provider model — "These methods can differ from platform-as-a-service (PaaS), to infrastructure-as-a-service (IaaS), or software-as-a-service (SaaS)" — and can include CI/CD pipelines, serverless functions, identity platforms, and even the client's own "security services, such as AWS GuardDuty and Microsoft Defender for Cloud, and logging services, such as AWS CloudTrail and Google Cloud Audit Logs."[^t1526] Providers' own management APIs are built to answer exactly this kind of query once there's any identity to query with: "Azure tools and APIs, such as the Microsoft Graph API and Azure Resource Manager API, can enumerate resources and services, including applications, management groups, resources and policy definitions, and their relationships that are accessible by an identity."[^t1526] ATT&CK names purpose-built open-source tooling for this on two major providers: "Stormspotter is an open source tool for enumerating and constructing a graph for Azure resources and services, and Pacu is an open source AWS exploitation framework that supports several methods for discovering cloud services."[^t1526]

## Discovering exposed cloud storage objects

The second question — what's actually reachable — is most often answered on cloud object storage, because providers expose it through predictable, enumerable APIs by design. ATT&CK's Cloud Storage Object Discovery technique: "Adversaries may enumerate objects in cloud storage infrastructure," and, "after identifying available storage services (i.e. Cloud Infrastructure Discovery) adversaries may access the contents/objects stored in cloud infrastructure. Cloud service providers offer APIs allowing users to enumerate objects stored within cloud storage. Examples include ListObjectsV2 in AWS and List Blobs in Azure."[^t1619] A misconfigured bucket or container answers that same listing call to anyone, with no credential at all — which is why bucket and container discovery is one of the highest-yield, lowest-effort checks in a cloud recon pass: naming conventions (an organization's name, a product name, a common suffix like `-backup` or `-prod`) are guessed or pulled from the OSINT and DNS passes, then checked against each provider's own public listing endpoint.

## Why this differs from on-premises recon

- **No network to scan.** There's no IP range to sweep; discovery means enumerating a provider's namespace (bucket names, resource names) or querying its management API, not probing ports.
- **Authorization still has provider-specific edges.** The client's authorization covers their own assets; a shared or multi-tenant cloud resource may need the provider's own permission too — the same "third-party host" rule [work within scope](../../../skills/offensive_security/methodology/work_within_scope/SKILL.md) states for any hosting, ISP, or managed-security provider.
- **Passive and active blur.** Querying a public bucket-listing API is, strictly, an active request to infrastructure the provider — not necessarily the client — controls; whether it counts as in-scope reconnaissance depends on what the scope file says about third-party-hosted assets.

## What this feeds

Cloud services and exposed storage objects are their own layer in [attack surface mapping](attack_surface_mapping.md)'s target picture, often the one most likely to turn up something immediately reportable (an open bucket) rather than something that needs further testing.

## References

[^t1526]: MITRE ATT&CK, *Cloud Service Discovery, Technique T1526*, Enterprise Matrix. https://attack.mitre.org/techniques/T1526/ (accessed 2026-12-12).
[^t1619]: MITRE ATT&CK, *Cloud Storage Object Discovery, Technique T1619*, Enterprise Matrix. https://attack.mitre.org/techniques/T1619/ (accessed 2026-12-12).
