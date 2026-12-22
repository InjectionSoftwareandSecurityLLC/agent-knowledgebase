---
title: Zero Trust Architecture
summary: "What NIST SP 800-207 means by zero trust, and how a small team turns it into practice: no public admin surfaces, identity-aware access over a mesh VPN (Tailscale or WireGuard), deny-by-default grants, tags for servers, key expiry and tested policies."
sensitivity: public
skills:
  - ../../../skills/defensive_security/identity_and_access/zero_trust_access/SKILL.md
external:
  - path: ../../engineering/infrastructure/cloud_networking_and_identity.md
    by: author
    summary: >
      Cloud network layout and security groups; the perimeter that zero trust
      access sits behind.
last_verified: 2026-12-19
---

# Zero Trust Architecture

> **In short:** Zero trust means no request is trusted because of where it comes from. Every access to a resource is decided per request from who is asking, from what device, for what, and is limited to the least that task needs. For a small team that translates into admin surfaces nobody can reach from the internet, and a mesh VPN whose rules say exactly which person or machine may reach which port.

"Zero trust" is used as a product label, which hides a simple idea. NIST's Special Publication 800-207 defines it, in the publication's words, as "a collection of concepts and ideas designed to minimize uncertainty in enforcing accurate, least privilege per-request access decisions in information systems and services in the face of a network viewed as compromised."[^nist] The aim is to stop unauthorized access to data and services while making enforcement as granular as possible, so that approved subjects (a combination of user, application or service, and device) can reach a resource to the exclusion of everyone else.[^nist]

## Why the perimeter model fails

NIST describes the older approach as perimeter-focused: authenticated subjects are given authorized access to a broad collection of resources once they are on the internal network. As a result, "unauthorized lateral movement within the environment has been one of the biggest challenges" for the agencies it was written for.[^nist] The same shape appears in small setups: a VPN that, once joined, reaches every server, a database on a private subnet with a shared password, a home lab on the same flat network as the production admin tools. One stolen laptop or one compromised container then has the run of everything.

## The tenets

NIST lists seven tenets as the ideal goal, while acknowledging that not all may be fully implemented in their purest form.[^nist] In short:

1. All data sources and computing services are resources.
2. All communication is secured regardless of network location; being on the internal network does not imply trust.
3. Access to individual resources is granted per session, with the least privilege needed, and access to one resource does not grant access to another.
4. Access is determined by dynamic policy, including the observable state of the client identity, the application and the requesting asset.
5. The enterprise monitors the integrity and security posture of all assets; no asset is inherently trusted.
6. Authentication and authorization are dynamic and strictly enforced before access is allowed, with continual reevaluation, using multifactor authentication for access to some or all resources.
7. The enterprise collects as much information as possible about assets, network and access requests, and uses it to improve policy.[^nist]

NIST's abstract model has two parts worth naming: a **policy decision point** that decides, and a **policy enforcement point** that enables, monitors and eventually terminates the connection between a subject and a resource.[^nist] In a small team these are not separate products; in this article's mapping, a mesh VPN's coordination service plus the per-device firewall is the decision and enforcement pair; the identity provider is the source of "who".

NIST also notes that these tenets apply to work inside an organization and with partners, not to anonymous public or consumer-facing processes.[^nist] Your customers logging in to the product are a different problem, covered by application authentication.

## What it means for a small team

Zero trust is a direction, so pick the changes with the most effect first.

**1. Take admin surfaces off the internet.** SSH, databases, dashboards, queue consoles, an LLM server's API, the control panel of an agent: none should listen on a public address. Put them behind the mesh VPN. [Attack surface management](../network_defense/README.md) shows how to find what is exposed now.

**2. Identity on the network layer.** A mesh VPN tied to your identity provider turns "on the VPN" into *this person, on this device*. Tailscale, for example, authenticates and encrypts SSH connections over WireGuard using node keys and checks them against the access policy.[^ts-ssh]

**3. Deny by default, then allow narrowly.** A flat *everyone reaches everything* network contradicts tenet 3. See the policy example below.

**4. Strong authentication for the humans.** CISA urges all organizations to implement phishing-resistant MFA as part of applying zero trust principles.[^cisa] See [phishing-resistant authentication](phishing_resistant_authentication.md).

**5. Short-lived credentials for machines.** [Workload identity](workload_identity.md) is the machine counterpart of tenet 3.

**6. Log the access decisions.** Tenet 7 is, in practice, logging who reached what and alerting on the unusual ([security logging](../detection_and_monitoring/README.md)).

## A mesh VPN with Tailscale

### The default policy is permissive

When you first create a tailnet, the default policy file enables communication between all devices.[^ts-acl] Tailscale's access rules are deny-by-default, but "in the absence of an acls section in the tailnet policy file, Tailscale applies the default allow all policy"; to deny all traffic, use an empty object for the `acls` section.[^ts-acl] The first hardening step is therefore to replace the default with explicit rules. Tailscale now recommends grants, a newer syntax that provides all original ACL functionality plus more; ACLs continue to work, and grants are the recommended choice for new configurations.[^ts-acl] Both are deny-by-default and written in a policy file in HuJSON.[^ts-acl]

### Users, tags and key expiry

Tags group non-human devices such as servers; they are defined by their owners in `tagOwners`, and only a tag's owners can apply it.[^ts-tags] Applying a tag removes the device's user identity: a device has either a tag or a user, not both, and Tailscale advises using tags only for non-human machines, since tagging a person's laptop would leave it on the network after the person is removed.[^ts-tags] Two consequences for security:

- **Key expiry.** Users must periodically reauthenticate each device; the default expiry for new domains is 180 days, and expired keys stop connections.[^ts-expiry] A device that is tagged for the first time has key expiry disabled by default.[^ts-tags] That suits servers that should not drop off the network, but it means a compromised tagged machine stays in the tailnet until you remove it. Limit who can own and apply tags, and review tagged devices.
- **Tag ownership is privilege.** Tag owners can be users, groups or other tags, and tags can own tags; Tailscale's docs ask you to consider each tag's owners carefully.[^ts-tags] Whoever can apply `tag:prod` can place a device that your grants treat as production.

### Tailscale SSH and check mode

With Tailscale SSH, Tailscale handles authentication and authorization of SSH connections: it claims port 22 on the Tailscale address for enabled devices and routes that traffic to an SSH server run by Tailscale.[^ts-ssh] An SSH access rule has an action of `accept` (users already authenticated in the tailnet) or `check`, which requires the user to reauthenticate with the identity provider periodically; the default check period is 12 hours.[^ts-ssh] Both a network rule and an SSH rule must permit a connection.[^ts-ssh] Use `check` for production hosts and for `root`.

### Write the policy, then test it

Policy tests make assertions about the access policy that run every time the policy file changes; if one fails, Tailscale rejects the updated file with an error.[^ts-syntax] Tailscale's own example uses a test that fails if a user is accidentally granted access to a subnet.[^ts-acl] This policy grants admins SSH and HTTPS to production, lets production reach the database port only, and pins those facts in tests (the email address and tag names are examples; the file is HuJSON, shown here as plain JSON):

```json
{
  "groups": { "group:admins": ["alice@example.com"] },
  "tagOwners": {
    "tag:prod": ["group:admins"],
    "tag:db": ["group:admins"]
  },
  "grants": [
    { "src": ["group:admins"], "dst": ["tag:prod"], "ip": ["tcp:22", "tcp:443"] },
    { "src": ["tag:prod"], "dst": ["tag:db"], "ip": ["tcp:5432"] }
  ],
  "ssh": [
    {
      "action": "check",
      "src": ["group:admins"],
      "dst": ["tag:prod"],
      "users": ["deploy"]
    }
  ],
  "tests": [
    { "src": "group:admins", "accept": ["tag:prod:443"], "deny": ["tag:db:5432"] },
    { "src": "tag:prod", "accept": ["tag:db:5432"], "deny": ["tag:db:22"] }
  ],
  "sshTests": [
    { "src": "alice@example.com", "dst": ["tag:prod"], "check": ["deploy"], "deny": ["root"] }
  ]
}
```

Grants' `ip` field sets protocol and port, for example `"tcp:443"`.[^ts-grants] Test destinations take the form `host:port` with a single numeric port and cannot use wildcards or CIDR ranges; the `src` can be a user, group or tag.[^ts-syntax] Admins here cannot reach the database directly, and the test says so. Keep the policy file in a repository and review changes like code; Tailscale documents editing it through the admin console, a GitOps flow or the API.[^ts-acl]

Two limits to remember. Access rules do not limit the discovery of routes: a subnet router or exit node has to be restricted independently, and Tailscale suggests a test that fails if a rule accidentally grants access.[^ts-acl] And a rule over the mesh does not replace the service's own authentication: a database still needs its own credentials and a TLS connection ([data lifecycle](../data_protection/data_lifecycle.md)).

## Plain WireGuard

WireGuard is the tunnel Tailscale builds on. Its quick start shows the model: create an interface, assign an address, and add each peer with its public key, an allowed IP range and an endpoint, using `wg set` or a configuration file.[^wg] Generate keys with a restrictive `umask 077` so the private key file is not world-readable.[^wg] The quick start describes the tunnel and its keys and says nothing about users, groups, key expiry or policy tests. On that basis, plain WireGuard fits a handful of fixed machines you manage as files in a repository; once people, devices and roles change, the identity and policy layer is what a coordination service adds, and it is also work you must do yourself if you go without. That last judgement is this article's reading, not the WireGuard project's.

## Traps that really bite

- Leaving the default allow-all policy in place after "setting up the VPN".
- Tagging people's laptops, which removes the user identity and keeps the device after the person leaves.
- Tagged servers that never expire, and nobody who reviews the list.
- A mesh rule that lets production reach the whole tailnet, so one compromised host reaches the admins' laptops.
- Treating the mesh as authentication, with services on it that have no credentials.
- No policy tests, so a convenient rule added in a hurry silently opens a path.

## Further reading

- NIST, *Zero Trust Architecture* (SP 800-207): sections 2 and 3 for the tenets and the logical components.
- Tailscale, *Manage permissions using ACLs*, *Grants*, *Tags*, *Tailscale SSH* and *Key expiry*.
- WireGuard, *Quick Start*.

## References

[^nist]: Rose, S., Borchert, O., Mitchell, S., Connelly, S., *Zero Trust Architecture*, NIST Special Publication 800-207, August 2020, sections 1 and 2. https://nvlpubs.nist.gov/nistpubs/SpecialPublications/NIST.SP.800-207.pdf (accessed 2026-12-19).
[^cisa]: Cybersecurity and Infrastructure Security Agency, *Implementing Phishing-Resistant MFA*, October 2022. https://www.cisa.gov/sites/default/files/publications/fact-sheet-implementing-phishing-resistant-mfa-508c.pdf (accessed 2026-12-19).
[^ts-acl]: Tailscale, *Manage permissions using ACLs*, Tailscale Docs. https://tailscale.com/kb/1018/acls (accessed 2026-12-19).
[^ts-syntax]: Tailscale, *Syntax reference for the tailnet policy file*, Tailscale Docs. https://tailscale.com/kb/1337/policy-syntax (accessed 2026-12-19).
[^ts-grants]: Tailscale, *Grants*, Tailscale Docs. https://tailscale.com/kb/1324/grants-syntax (accessed 2026-12-19).
[^ts-tags]: Tailscale, *Group devices with tags*, Tailscale Docs. https://tailscale.com/kb/1068/tags (accessed 2026-12-19).
[^ts-ssh]: Tailscale, *Tailscale SSH*, Tailscale Docs. https://tailscale.com/kb/1193/tailscale-ssh (accessed 2026-12-19).
[^ts-expiry]: Tailscale, *Key expiry*, Tailscale Docs. https://tailscale.com/kb/1028/key-expiry (accessed 2026-12-19).
[^wg]: WireGuard, *Quick Start*. https://www.wireguard.com/quickstart/ (accessed 2026-12-19).
