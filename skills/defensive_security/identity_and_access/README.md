---
sensitivity: public
---

# Identity and Access

Procedures for securing accounts, cloud identities, zero trust admin access and Active Directory / Entra ID. The explanations are in [wiki/defensive_security/identity_and_access](../../../wiki/defensive_security/identity_and_access/README.md).

| Skill | Use when |
|---|---|
| [secure_admin_accounts](secure_admin_accounts/SKILL.md) | Securing the email, registrar, GitHub, cloud root, payment and password-manager accounts that can take over everything, or planning break-glass recovery |
| [least_privilege_cloud_iam](least_privilege_cloud_iam/SKILL.md) | Replacing long-lived cloud keys in CI or servers, writing OIDC trust policies, or trimming cloud permissions |
| [zero_trust_access](zero_trust_access/SKILL.md) | Putting SSH, databases and admin tools behind a mesh VPN (Tailscale or WireGuard) with deny-by-default rules |
| [audit_active_directory](audit_active_directory/SKILL.md) | Auditing or hardening Windows Active Directory and Microsoft Entra ID with PingCastle, Purple Knight, BloodHound CE, tiering, Protected Users, Windows LAPS and Kerberos hygiene |
