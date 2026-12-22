---
title: Active Directory and Entra ID Security
summary: "Auditing and hardening Windows Active Directory and Microsoft Entra ID for blue teams: PingCastle, Purple Knight and BloodHound Community Edition, the tiered administration model, Protected Users, Windows LAPS, Kerberos AES and krbtgt rotation, and Entra ID equivalents."
sensitivity: public
skills:
  - ../../../skills/defensive_security/identity_and_access/audit_active_directory/SKILL.md
external:
  - path: ../../../skills/offensive_security/SKILL.md
    by: author
    summary: >
      Offensive security domain covering credential attacks, Active Directory
      enumeration and lateral movement; linked here so defensive pages refer to
      attack technique rather than duplicating it.
last_verified: 2026-12-21
---

# Active Directory and Entra ID Security

> **In short:** Active Directory compromises rarely need a software exploit; they follow forgotten delegations, stale admin accounts, NTLM and RC4 Kerberos downgrades, and Tier 0 credentials left on workstations. Audit the domain with PingCastle, Purple Knight and BloodHound Community Edition, separate control-plane administration from servers and laptops, lock high-privilege admins into Protected Users, rotate local admin passwords with Windows LAPS, and enforce AES and periodic `krbtgt` resets.

An Active Directory forest accumulates years of group memberships, ACL edits, domain trusts and legacy protocol exceptions. Even a small team that inherits a Windows domain or runs hybrid identity with Microsoft Entra ID faces an identity graph where one over-permissioned helpdesk group or one service account with Kerberos delegation gives an attacker a path to Domain Admin. For the offensive mechanics behind these attack paths, see the [security domain](../../../skills/offensive_security/SKILL.md); this article covers how defenders find and close them.

## Auditing tools and how to choose

Three established tools cover different questions when assessing Active Directory and Entra ID:

| Need | Tool | How to choose |
|---|---|---|
| Fast maturity score and prioritized checklist | **PingCastle** | Best first run: generates an HTML healthcheck score across trusts, stale objects, privileged accounts and anomalies, plus an Entra ID mode.[^pingcastle-readme] |
| Indicator-based AD, Entra ID and Okta posture check | **Purple Knight** | Strong companion check: GUI-driven scan mapping Indicators of Exposure and Compromise to MITRE ATT&CK with remediation guidance.[^purple-knight] |
| Shortest attack paths across groups, ACLs and sessions | **BloodHound Community Edition** | Use after fixing obvious hygiene to trace multi-hop paths to Domain Admin, AD CS and Entra Global Admin using graph queries.[^bloodhound-readme] |

**PingCastle** (`netwrix/pingcastle`, acquired by Netwrix) produces a risk score and prioritized findings in minutes via `healthcheck` (AD), `entraid` (Entra ID), `carto` (trust map) and `scanner` (workstation checks).[^pingcastle-readme] **Licensing:** the Open Source / Community edition is licensed under the Non-Profit Open Software License 3.0; Netwrix's README explicitly states that "Organizations may use PingCastle internally without purchasing a license, even in for-profit companies" (including their contracted IT service providers), whereas "You cannot monetize PingCastle or offer it as a paid service to others under this license."[^pingcastle-readme] Service providers auditing client environments need the commercial Service Providers license (starting at $1,000 per assessment), and PingCastle Enterprise (starting at $30 per identity per year) adds a central web console and history.[^pingcastle-services] Reports stay local unless you upload them yourself.

**Semperis Purple Knight** is a free proprietary GUI tool from Semperis covering Active Directory, Microsoft Entra ID and Okta.[^purple-knight] It requires downloading from Semperis (with registration), is closed source, and runs locally to produce a report card of security gaps and remediation steps.[^purple-knight]

**BloodHound Community Edition (CE)** (`SpecterOps/BloodHound`) "leverages graph theory to reveal hidden and often unintended relationships across identity and access management systems", using a Go API, React UI, PostgreSQL and Neo4j fed by collectors such as `SharpHound` (Active Directory) and `AzureHound` (Entra ID and Azure).[^bloodhound-readme] BloodHound CE is free and self-hosted (Apache-2.0 for BloodHound; GPL-3.0 for SharpHound), while SpecterOps sells BloodHound Enterprise as a commercial platform.[^bloodhound-readme] **Confidentiality warning:** run BloodHound CE on an isolated admin host, and treat SharpHound or AzureHound collection archives as Tier 0 secrets — they contain a complete blueprint of every privilege path in your directory.

### Maturity of the open-source tools (as of 2026-12)

Release dates and last-push dates below come from each project's GitHub repository; none is archived.[^gh] Purple Knight is proprietary freeware without a public GitHub release feed and is omitted from the repo table.

| Tool | What it is | License | Maintainer | Latest release | Last push |
|---|---|---|---|---|---|
| PingCastle | AD and Entra ID risk scanner | Non-Profit OSL 3.0 (internal use); commercial tiers | Netwrix | 4.1.3 (2026-12-15) | 2026-12-15 |
| BloodHound CE | Identity attack-path graph server | Apache-2.0 | SpecterOps | v9.11.2 (2026-12-16) | 2026-12-19 |
| SharpHound | AD data collector for BloodHound | GPL-3.0 | SpecterOps | v2.18.0 (2026-11-12) | 2026-12-18 |

## Tiered administration and the Enterprise Access Model

The single highest-leverage structural defense in Active Directory is preventing high-privilege credentials from touching lower-trust machines. Microsoft's Enterprise Access Model divides administration into planes:[^eam]

- **Tier 0 (Control plane):** Domain Controllers, identity synchronization servers (Entra Connect), Active Directory Certificate Services (AD CS), identity admins and privileged access management. Compromise here means compromise of the entire directory.
- **Tier 1 (Management / Server plane):** Application servers, databases and file servers. Tier 0 admins never log into Tier 1 hosts.
- **Tier 2 (Workstation / User plane):** User laptops and desktops. Neither Tier 0 nor Tier 1 admins log into Tier 2 hosts.

Enforce separation with Group Policy (`Deny log on locally`, `Deny log on through Remote Desktop Services`, `Deny access to this computer from the network`) so Tier 0 accounts physically cannot authenticate to workstations or member servers, and pair workstations with Credential Guard so local LSA secrets remain isolated in virtualization-based security ([endpoint hardening](../hardening/endpoint_hardening.md)).

## Protected Users and Windows LAPS

Two built-in Windows controls eliminate common credential-theft paths:

- **Protected Users security group:** Adding human privileged accounts (Domain Admins, Enterprise Admins, Tier 0 operators) to the built-in `Protected Users` group enforces nonconfigurable hardening: NTLM stops caching plaintext credentials or NT hashes, Kerberos stops using DES or RC4 keys and stops caching keys after obtaining the initial TGT, delegation (unconstrained and constrained) is blocked, and "The Protected Users group applies nonconfigurable settings to TGT expiration for every member account", capping TGT lifetime at four hours without renewal.[^protected-users] Because offline sign-in and NTLM are blocked, test on non-service admin accounts first and never add machine or service accounts that require Kerberos delegation.
- **Windows LAPS:** Shared local administrator passwords let one compromised workstation unlock the entire fleet. Windows LAPS rotates unique local admin passwords per machine and backs them up to Active Directory (with ACL protection and optional encryption) or Microsoft Entra ID, plus DSRM passwords on Domain Controllers.[^laps]

## Kerberos hygiene: AES and krbtgt rotation

**Retire DES and RC4.** Kerberos supports `AES128_HMAC_SHA1` and `AES256_HMAC_SHA1`, whereas `RC4_HMAC_MD5` and DES (`DES_CBC_MD5`) are weaker legacy suites that Windows Server 2008 R2 and later no longer enable DES for by default.[^kerberos-enc] Audit which accounts still negotiate RC4 (for example via PingCastle and Windows Event ID 4768/4769 encryption-type fields), enable AES encryption types on service accounts and domain trusts, and restrict RC4 via policy once legacy dependencies are cleared. Note that members of `Protected Users` fail preauthentication if DES or RC4 is attempted: "Kerberos preauthentication failed because DES and RC4 encryption types can't be used when the account is a member of the Protected Users security group."[^protected-users]

**Rotate `krbtgt` twice.** The `krbtgt` account signs every Kerberos TGT in the domain; if an attacker extracts its hash, they can forge Golden Tickets that survive ordinary password changes. Microsoft's recovery guidance states: "You should perform this operation twice. You must wait 10 hours between password resets."[^krbtgt] The `krbtgt` account keeps a password history of two keys, so resetting it once leaves the previous key valid for ticket validation; resetting twice with at least the maximum ticket lifetime (10 hours by default) between resets clears the old key without invalidating active users' sessions.[^krbtgt] Rotate `krbtgt` after any Tier 0 incident and on a scheduled cadence (commonly every 6–12 months).

## Microsoft Entra ID equivalents

Organizations moving from on-premises AD to cloud-first or hybrid Microsoft Entra ID keep the same isolation goals using Entra-native controls:

| Active Directory control | Entra ID equivalent | Key caveat |
|---|---|---|
| Organizational Units (OUs) and delegated ACLs | **Administrative Units** | Scope admin roles to specific users, groups or devices; "Adding a group to an administrative unit brings the group itself into the management scope of the administrative unit, but not the members of the group."[^au] |
| Standing Domain Admin / Tier 0 groups | **Privileged Identity Management (PIM)** | "Privileged Identity Management provides time-based and approval-based role activation to mitigate the risks of excessive, unnecessary, or misused access permissions on resources that you care about." Requires Entra ID Governance / P2 licensing.[^pim] |
| Group Policy logon restrictions + MFA | **Conditional Access** | Require phishing-resistant MFA and compliant/managed devices for admin portals and sensitive apps ([phishing-resistant authentication](phishing_resistant_authentication.md)).[^ca] |
| AD-backed Windows LAPS | **Entra ID Windows LAPS** | Backs up rotated local admin passwords directly to Entra ID for cloud-joined Windows devices.[^laps] |
| Tier 0 isolation of Entra Connect | **Keep Entra Connect in Tier 0** | Treat the sync server and its service accounts as Domain Admin-equivalent Tier 0 assets under the Enterprise Access Model.[^eam] |

## Checking Tier 0 separation in an export

After exporting group and ACL data (or testing a domain audit JSON snapshot), a small script can catch common Tier 0 hygiene mistakes such as Domain Admins outside `Protected Users` or stale accounts with non-expiring passwords:

<!-- check: run -->
```python
import json

SNAPSHOT = json.loads("""
{
  "tier0_admins": [
    {"sam": "adm-alice", "protected_users": true, "enabled": true, "aes_only": true},
    {"sam": "adm-legacy", "protected_users": false, "enabled": true, "aes_only": false}
  ]
}
""")

def audit_tier0(data):
    findings = []
    for acct in data["tier0_admins"]:
        if not acct["enabled"]:
            continue
        if not acct["protected_users"]:
            findings.append(f"{acct['sam']}: not in Protected Users")
        if not acct["aes_only"]:
            findings.append(f"{acct['sam']}: AES-only Kerberos not enforced")
    return findings

for f in audit_tier0(SNAPSHOT):
    print(f)
```

Output:

<!-- check: output -->
```
adm-legacy: not in Protected Users
adm-legacy: AES-only Kerberos not enforced
```

## Further reading

- [Phishing-Resistant Authentication and Admin Accounts](phishing_resistant_authentication.md): protecting break-glass and cloud admin accounts with FIDO2 keys.
- [Endpoint Hardening](../hardening/endpoint_hardening.md): Credential Guard, Windows LAPS and BitLocker on Tier 2 laptops.
- [Security domain](../../../skills/offensive_security/SKILL.md): offensive AD enumeration and credential attack techniques that these controls mitigate.

## References

[^pingcastle-readme]: Netwrix, *PingCastle README*. https://raw.githubusercontent.com/netwrix/pingcastle/master/README.md (accessed 2026-12-21).
[^pingcastle-services]: Netwrix / PingCastle, *Services*. https://www.pingcastle.com/services/ (accessed 2026-12-21).
[^purple-knight]: Semperis, *Purple Knight: Active Directory Security Assessment*. https://www.semperis.com/purple-knight/ (accessed 2026-12-21).
[^bloodhound-readme]: SpecterOps, *BloodHound README*. https://raw.githubusercontent.com/SpecterOps/BloodHound/main/README.md (accessed 2026-12-21).
[^gh]: GitHub API, `repos/OWNER/REPO` and `repos/OWNER/REPO/releases/latest` for each project in the table (accessed 2026-12-21).
[^eam]: Microsoft, *Enterprise access model - Privileged access*, Microsoft Learn. https://learn.microsoft.com/en-us/security/privileged-access-workstations/privileged-access-access-model (accessed 2026-12-21).
[^protected-users]: Microsoft, *Protected Users Security Group in Windows Server*, Microsoft Learn. https://learn.microsoft.com/en-us/windows-server/security/credentials-protection-and-management/protected-users-security-group (accessed 2026-12-21).
[^laps]: Microsoft, *Windows LAPS Overview: Manage Admin Passwords*, Microsoft Learn. https://learn.microsoft.com/en-us/windows-server/identity/laps/laps-overview (accessed 2026-12-21).
[^kerberos-enc]: Microsoft, *Network security: Configure encryption types allowed for Kerberos*, Microsoft Learn. https://learn.microsoft.com/en-us/windows/security/threat-protection/security-policy-settings/network-security-configure-encryption-types-allowed-for-kerberos (accessed 2026-12-21).
[^krbtgt]: Microsoft, *AD Forest Recovery - Reset the krbtgt password*, Microsoft Learn. https://learn.microsoft.com/en-us/windows-server/identity/ad-ds/manage/ad-forest-recovery-resetting-the-krbtgt-password (accessed 2026-12-21).
[^au]: Microsoft, *Administrative units in Microsoft Entra ID*, Microsoft Learn. https://learn.microsoft.com/en-us/entra/identity/role-based-access-control/administrative-units (accessed 2026-12-21).
[^pim]: Microsoft, *What is Privileged Identity Management?*, Microsoft Learn. https://learn.microsoft.com/en-us/entra/id-governance/privileged-identity-management/pim-configure (accessed 2026-12-21).
[^ca]: Microsoft, *Microsoft Entra Conditional Access: Zero Trust Policy Engine*, Microsoft Learn. https://learn.microsoft.com/en-us/entra/identity/conditional-access/overview (accessed 2026-12-21).
