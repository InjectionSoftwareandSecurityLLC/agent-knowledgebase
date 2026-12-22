---
sensitivity: public
---

# Identity and Access

Who and what can get in: phishing-resistant authentication and the accounts that can take over everything, short-lived credentials for pipelines and servers, zero trust access to admin surfaces, and Active Directory / Entra ID defense. The matching how-to skills are in [skills/defensive_security/identity_and_access](../../../skills/defensive_security/identity_and_access/README.md).

| Article | What it explains |
|---|---|
| [Phishing-Resistant Authentication and Admin Accounts](phishing_resistant_authentication.md) | Why passkeys and security keys beat codes, what NIST SP 800-63B-4 and CISA say, protecting email, registrar, GitHub, cloud root, payments and the password manager, and break-glass recovery |
| [Workload Identity and Least-Privilege Cloud Access](workload_identity.md) | GitHub Actions OIDC to AWS and Google Cloud, writing trust policies that admit only your jobs, and keeping cloud permissions small |
| [Zero Trust Architecture](zero_trust_architecture.md) | NIST SP 800-207, and zero trust access for a small team with a mesh VPN: Tailscale grants, tags, key expiry, SSH check mode and policy tests, and plain WireGuard |
| [Active Directory and Entra ID Security](active_directory_security.md) | Auditing AD and Entra ID with PingCastle, Purple Knight and BloodHound CE, tiered admin separation, Protected Users, Windows LAPS, Kerberos AES and krbtgt resets, and Entra ID equivalents |
