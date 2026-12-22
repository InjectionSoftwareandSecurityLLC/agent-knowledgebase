---
name: audit_configuration
description: >
  Measure hosts, containers, Kubernetes, Windows, macOS and cloud accounts
  against CIS Benchmarks, DISA STIGs or vendor baselines, detect drift, and
  record accepted deviations. Use when auditing hardening posture, proving
  compliance, or checking for configuration drift.
sensitivity: public
wiki:
  - ../../../../wiki/defensive_security/hardening/hardening_benchmarks_and_auditing.md
external: []
---

# Audit Configuration

**Use this when:** verifying a host, container runtime, cluster, endpoint or cloud account against a written hardening benchmark, or checking for configuration drift.

## Rules
- Pick and name the benchmark and exact version first (CIS Level 1 default; CIS Level 2 as a menu; DISA STIG only when required; Microsoft Security Compliance Toolkit for Windows).
- Treat benchmark scores as comparable only against the same tool over time, never across tools.
- Keep the baseline in provisioning code or policy-as-code so scans verify code, not manual edits.
- Never upload scan output to a vendor cloud unless deliberately chosen (for example, keep Lynis `--upload` and Steampipe telemetry off unless opted in).
- Every failed rule you keep must be recorded in the repository with rule ID, reason, compensating control, named owner and review date (at most one year out), and muted in the scan config by ID.

## Tools

| Need | Default | Alternatives | Notes |
|---|---|---|---|
| Linux host quick audit | Lynis | OpenSCAP (`oscap`) with ComplianceAsCode content when you need a named CIS or STIG report; Ansible Lockdown roles to apply fixes | GPL-3.0 / LGPL-2.1; free, self-hosted; Lynis `--upload` sends to paid Lynis Enterprise |
| Docker host audit | `docker-bench-security` | `trivy` for image and config checks | Apache-2.0; free; checks CIS Docker v1.6.0 (behind CIS v1.9.1); needs host PID/network access |
| Kubernetes cluster audit | `kube-bench` | `kubescape` for NSA-CISA and MITRE frameworks and manifests | Apache-2.0; free, self-hosted; control-plane checks skip on managed clusters |
| Cloud account audit | Prowler CLI | Steampipe + Powerpipe for SQL dashboards; AWS Security Hub CSPM if already paying; ScoutSuite as legacy fallback | Apache-2.0 (Prowler); free CLI; Prowler Cloud paid; set `STEAMPIPE_TELEMETRY=none` |
| Windows baseline audit | Microsoft Security Compliance Toolkit + Policy Analyzer | HardeningKitty (PowerShell script); Intune security baselines if Intune-managed | Free Microsoft tools; HardeningKitty MIT; local execution |
| macOS baseline audit | macOS Security Compliance Project (mSCP) | CIS Benchmark via MDM compliance checks; CIS-CAT Lite for select platforms | Free open source (NIST/partners); CIS-CAT Pro needs paid SecureSuite |

## Steps
1. Choose the platform benchmark and version; start at CIS Level 1 (or vendor baseline).
2. Run the platform's default scanner locally or in CI and save the dated report.
3. Separate real gaps from intentional deviations; fix gaps in provisioning code, not by hand.
4. For each intentional deviation, add a mute entry with rule ID, reason, compensating control, owner and review date (`<= 1 year`).
5. Schedule weekly (or post-change) scans and diff against the previous report to alert only on *new* failures.
6. Re-baseline after major OS, benchmark or cloud-service changes.

## Decisions
- If an auditor or contract requires a named CIS or STIG profile on Linux → use OpenSCAP with ComplianceAsCode instead of Lynis alone.
- If a check breaks a required product feature → keep the feature, add a compensating control, and record a dated exception.
- If unsure → grill the maintainer.
