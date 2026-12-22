---
name: audit_active_directory
description: >
  Audit and harden Windows Active Directory and Microsoft Entra ID for blue
  teams: run PingCastle, Purple Knight and BloodHound Community Edition
  defensively, enforce Tier 0 separation, add admins to Protected Users,
  deploy Windows LAPS, enforce Kerberos AES and rotate krbtgt. Use when
  inheriting, auditing or hardening an AD or hybrid Entra ID domain.
sensitivity: public
wiki:
  - ../../../../wiki/defensive_security/identity_and_access/active_directory_security.md
external:
  - path: ../../../offensive_security/SKILL.md
    by: author
    summary: >
      Offensive domain covering Active Directory enumeration and credential
      attacks; linked for attack mechanics rather than duplicating them here.
---

# Audit Active Directory

**Use this when:** assessing or hardening a Windows Active Directory forest, hybrid Entra ID tenant, or Domain Controller environment for defensive posture.

## Rules
- Never log in with Tier 0 (Domain Admin, AD CS, Entra Connect) credentials on Tier 1 servers or Tier 2 workstations; enforce separation via GPO logon restrictions.
- Add human Tier 0 administrators to `Protected Users` (test first; never add service accounts that rely on NTLM or Kerberos delegation).
- Replace shared local admin passwords with Windows LAPS backed up to AD or Entra ID (not both on hybrid devices).
- Retire Kerberos DES and RC4 in favor of AES128/AES256; reset `krbtgt` **twice** with at least 10 hours (or longer than max ticket lifetime) between resets.
- Treat SharpHound/AzureHound collection archives and BloodHound CE graphs as Tier 0 secrets: keep them on an isolated admin host and delete old exports.
- Check PingCastle licensing before commercial consulting use (free for internal company audits under Non-Profit OSL 3.0; paid license required for auditing client organizations).
- Refer to the [security domain](../../../offensive_security/SKILL.md) for offensive attack mechanics rather than duplicating them in defensive playbooks.

## Tools

| Need | Default | Alternatives | Notes |
|---|---|---|---|
| AD & Entra risk score + checklist | PingCastle | Semperis Purple Knight (AD, Entra ID, Okta; proprietary freeware requiring download registration) | Non-Profit OSL 3.0; free for internal audits; commercial license for client audits ($1,000+/assessment) or Enterprise ($30/id/yr); runs locally |
| Multi-hop privilege path mapping | BloodHound Community Edition (+ SharpHound / AzureHound) | BloodHound Enterprise (paid SaaS) | Apache-2.0 (BloodHound) / GPL-3.0 (SharpHound); self-hosted Docker Compose; protect collector ZIPs as Tier 0 secrets |
| Local admin password rotation | Windows LAPS | — | Built into modern Windows; backs up to AD or Entra ID |
| Cloud identity hygiene (Entra ID) | Administrative Units + PIM + Conditional Access | PingCastle `entraid` + Purple Knight | PIM requires Entra ID Governance / P2 license; pair with [secure_admin_accounts](../secure_admin_accounts/SKILL.md) |

## Steps
1. Run `PingCastle` (`healthcheck` and `entraid` if hybrid) from a secured admin workstation; save the local HTML/XML baseline report.
2. Run `Purple Knight` as a second check for Indicators of Exposure and Compromise; merge high-priority findings.
3. Enforce Tier 0 / Tier 1 / Tier 2 logon restrictions via Group Policy and enable Credential Guard on endpoints ([harden_endpoints](../../hardening/harden_endpoints/SKILL.md)).
4. Add human Tier 0 admin accounts to `Protected Users` and deploy Windows LAPS across workstations and servers.
5. Audit Kerberos encryption types (Event IDs 4768/4769), migrate legacy accounts off RC4/DES to AES, and schedule a double `krbtgt` reset (`>= 10h` gap).
6. Run `SharpHound` + self-hosted `BloodHound CE` to trace remaining ACL, group and AD CS paths to Tier 0; break shortest paths, then securely delete collector exports.
7. In Microsoft Entra ID, scope delegated admin roles with Administrative Units, require JIT activation via PIM, and enforce phishing-resistant MFA with Conditional Access.

## Decisions
- If you are auditing a third-party client organization → purchase PingCastle's Service Providers license or use BloodHound CE / Purple Knight under their respective terms.
- If a Domain Controller or Tier 0 account compromise is suspected → isolate, reset `krbtgt` twice (`>= 10h` apart), and follow [respond_to_security_incident](../../incident_response/respond_to_security_incident/SKILL.md).
- If unsure → grill the maintainer.
