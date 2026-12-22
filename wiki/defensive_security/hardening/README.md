---
sensitivity: public
---

# Hardening

Security baselines and configuration auditing for Linux hosts, containers, Kubernetes clusters, endpoints and cloud accounts. The matching how-to skills are in [skills/defensive_security/hardening](../../../skills/defensive_security/hardening/README.md).

| Article | What it explains |
|---|---|
| [Linux Host Hardening](linux_host_hardening.md) | Automatic updates, SSH keys only, minimal services, a default-deny firewall and persistent logs, with CIS and NIST SP 800-123 as references |
| [Container Hardening](container_hardening.md) | Non-root users, capabilities, read-only filesystems, the Docker socket, rootless mode, scanning, and Kubernetes Pod Security Standards |
| [Kubernetes Security](kubernetes_security.md) | Pod Security Admission, scoped RBAC, NetworkPolicies, Secrets encryption and GitOps secret tools, Kyverno/Gatekeeper, Cosign, audit logs, kube-bench, Kubescape and Falco |
| [Endpoint Hardening](endpoint_hardening.md) | Full-disk encryption (FileVault, BitLocker, LUKS), MDM choices (Fleet, Intune, Jamf, Iru), Windows LAPS and ASR, macOS tools, browser extension allowlists and lost-device response |
| [Cloud Account Baseline](cloud_account_baseline.md) | Root lockdown, MFA, organization audit logging, spend alerts, region and public-bucket controls, and VPS tokens |
| [Hardening Benchmarks and Configuration Auditing](hardening_benchmarks_and_auditing.md) | CIS Benchmarks, DISA STIGs and vendor baselines, free scanners (Lynis, OpenSCAP, docker-bench-security, kube-bench, Prowler, mSCP, Microsoft SCT), drift detection and accepted deviations |
