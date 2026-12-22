---
title: Hardening Benchmarks and Configuration Auditing
summary: "How to measure a system against a written hardening standard instead of guessing: what CIS Benchmarks, DISA STIGs and vendor baselines are, which free scanners check them (Lynis, OpenSCAP, docker-bench-security, kube-bench, Prowler, Microsoft's toolkit), how to choose among them, and how to accept a deviation on purpose."
sensitivity: public
skills:
  - ../../../skills/defensive_security/hardening/audit_configuration/SKILL.md
external: []
last_verified: 2026-12-19
---

# Hardening Benchmarks and Configuration Auditing

> **In short:** A hardening benchmark is a written list of settings; an audit tool reads your system and reports which ones differ. Pick the benchmark first (CIS is the usual one, DISA STIGs for US defense work, a vendor baseline for Windows), then the tool that checks it for your platform. Run it on a schedule, keep the results, and write down every deviation you accept with a reason and a review date.

The other articles in this section say *what* to harden: [Linux hosts](linux_host_hardening.md), [containers](container_hardening.md), [cloud accounts](cloud_account_baseline.md), [laptops](endpoint_hardening.md) and [Kubernetes](kubernetes_security.md). This one is about *proving* it, and about noticing when a change you made last month has quietly come undone.

## Benchmarks, baselines and STIGs

A **benchmark** is a consensus document. The Center for Internet Security (CIS) develops its Benchmarks with a community on its WorkBench site, and the PDFs are free: "CIS Benchmarks are distributed free of charge in PDF format."[^cis-faq] Other formats (XCCDF, Word, Excel) are for CIS SecureSuite members.[^cis-faq] Each Benchmark has a version tied to a product version. On 2026-12-19 the CIS page lists, for example, Ubuntu Linux 24.04 LTS at 2.0.0, Docker at 1.9.1, Kubernetes at 2.1.0, Microsoft Windows 11 Enterprise at 5.1.1 and Apple macOS 26 Tahoe at 2.0.0.[^cis-list] Always name the version you measured against.

A **STIG** (Security Technical Implementation Guide) is the United States Department of Defense's equivalent. NIST's glossary describes one as "Based on Department of Defense (DoD) policy and security controls." and as an "Implementation guide geared to a specific product and version."[^stig] A small commercial team rarely needs STIGs; a contractor that handles defense data may be required to use them.

**Vendor baselines** are the maker's own recommended settings. Microsoft publishes security baselines for Windows, Microsoft 365 Apps and Edge in its Security Compliance Toolkit, described as "a set of tools that allows enterprise security administrators to download, analyze, test, edit, and store Microsoft-recommended security configuration baselines for Windows and other Microsoft products."[^sct]

**Profiles.** CIS Benchmarks come in levels, and the useful habit is to start at Level 1 (the settings meant to cost little in usability) and read Level 2 as a menu, not a target. [Linux host hardening](linux_host_hardening.md) explains why a full Level 1 pass is the bar once a host is multi-user or holds customer data.

## What an audit tool does, and what it cannot

A scanner compares configuration to rules and prints pass, fail or not applicable. Three limits are worth knowing before you trust a score:

- **It measures settings, not security.** A passing score means the listed settings match; it says nothing about an unpatched application or a weak password.
- **Scores are not comparable across tools.** Each tool counts and weights differently. Compare a tool with itself over time.
- **Some checks are wrong for your system.** Benchmarks are written for the general case. Disabling a feature your product needs is not a hardening win, so a recorded exception is a normal outcome (see below).

## The tools

How to choose, in order: *what platform is it?* then *do I need a score for an auditor, or fixes for myself?* then *can it run unattended?*

| Platform | Default tool | When to prefer another |
|---|---|---|
| A Linux host, quick look | Lynis | OpenSCAP when you need a named CIS or STIG profile, with a report an auditor accepts |
| Linux hosts against CIS or STIG, repeatable | OpenSCAP with the SCAP Security Guide content | Ansible Lockdown roles when you also want to apply the fixes |
| Docker host and containers | docker-bench-security | kube-bench or Trivy for the Kubernetes side |
| Kubernetes cluster | kube-bench for the CIS Benchmark | kubescape for NSA-CISA and MITRE frameworks and for manifests; see [Kubernetes security](kubernetes_security.md) |
| AWS, Azure, GCP account | Prowler | Steampipe with Powerpipe when you want SQL over your configuration; the provider's own service (AWS Security Hub CSPM) when you already pay for it |
| Windows | Microsoft Security Compliance Toolkit baselines and Policy Analyzer | HardeningKitty for a script-based check; Intune security baselines when devices are Intune-managed |
| macOS | macOS Security Compliance Project (mSCP) | The CIS Benchmark with your MDM's compliance reporting |

**Lynis.** CISOfy describes it as a security auditing tool for "UNIX like Linux, macOS, BSD, and others", run on the system itself; it is open source under the GPL, available since 2007.[^lynis-readme][^lynis-site] You can run it from an unpacked tarball without installing it: `./lynis audit system`.[^lynis-site] It is the fastest first look and gives plain-language suggestions. It does not claim to apply CIS profiles line by line. Data leaves the machine only if you use the `--upload` option or the Lynis Collector, which the documentation says are meant to upload data to the central node of the paid Lynis Enterprise product.[^lynis-docs]

**OpenSCAP and the SCAP Security Guide.** OpenSCAP's manual says "The main goal of OpenSCAP is to perform configuration and vulnerability scans of a local system."[^oscap-manual] The `oscap` command evaluates a *data stream* (a bundle of rules) against a *profile* and writes an HTML report and machine-readable results.[^oscap-readme] It can also scan a remote machine over SSH with `oscap-ssh`.[^oscap-manual] The rules come from the ComplianceAsCode project, whose stated purpose is to create security policy content for platforms such as Red Hat Enterprise Linux, Fedora, Ubuntu, Debian and SUSE, as SCAP data streams, Ansible playbooks and Bash fix scripts.[^cac] OpenSCAP's own README says Windows support has been officially void since 1 February 2022.[^oscap-readme] Use it when you need a *named* profile and evidence an auditor will read.

**docker-bench-security.** "The Docker Bench for Security is a script that checks for dozens of common best-practices around deploying Docker containers in production. The tests are all automated, and are based on the CIS Docker Benchmark v1.6.0."[^dbs] Note the gap: the CIS page lists the Docker Benchmark at 1.9.1, so the script checks an older edition, and its latest tagged release is from December 2023 (see the table below).[^cis-list][^gh-dbs] It is still the quickest way to see daemon, image and runtime settings on one host. Run it, then read the findings with the current Benchmark open. It needs broad access to the host (the documented run command uses host networking and PID namespaces), so run it on hosts you own.[^dbs]

**kube-bench.** Checks "whether Kubernetes is deployed securely" against the CIS Kubernetes Benchmark; "Tests are configured with YAML files, making this tool easy to update as test specifications evolve."[^kube-bench] It runs as a Job in the cluster and needs access to the host's PID namespace and some host directories. On managed clusters (EKS, GKE, AKS) the control plane belongs to the provider, so only the node checks apply.

**Prowler.** An open-source (Apache-2.0) cloud security tool that checks AWS, Azure, Google Cloud, Kubernetes, GitHub and more against frameworks including CIS, NIST, CISA and MITRE ATT&CK.[^prowler-readme] The same engine runs in three forms: the open-source CLI and self-hosted server, the hosted Prowler Cloud, and Private Cloud.[^prowler-pricing] Prowler Cloud "costs $99 per cloud account per month, or $79 billed annually", where a cloud account is an AWS account, Google Cloud project, Azure subscription, GitHub repository or Microsoft 365 tenant.[^prowler-pricing] The free CLI is enough for a team of one to ten.

**Steampipe and Powerpipe.** Steampipe lets you query cloud APIs with SQL; Powerpipe runs benchmarks and dashboards on top, advertising "5,000+ open-source controls from CIS, NIST, PCI, HIPAA, FedRamp and more."[^steampipe][^powerpipe] Both are AGPL-3.0. Steampipe sends usage telemetry by default: "By default, Steampipe collects usage information to help assess features, usage patterns, and bugs."[^steampipe-telemetry] Set `STEAMPIPE_TELEMETRY=none` if that is a confidentiality problem for you.[^steampipe-telemetry]

**AWS Security Hub CSPM.** AWS's own posture service supports the AWS Foundational Security Best Practices standard and external frameworks such as CIS, PCI DSS and NIST.[^sechub] It is Region-scoped: "For full compliance with CIS AWS Foundations Benchmark security checks, you must enable Security Hub CSPM in all supported AWS Regions."[^sechub] It is a paid AWS service; check the current plans on the pricing page before turning it on.[^sechub-price]

**ScoutSuite** (NCC Group) takes "a point-in-time security-oriented view of the cloud account it was run in", with all analysis done offline from the gathered data.[^scout] Its latest release is from May 2024, so treat it as a fallback behind Prowler, not a default.

**Windows.** The Microsoft toolkit also ships Policy Analyzer, which highlights "the differences between versions or sets of Group Policies" and can compare GPOs against local policy, and LGPO.exe to apply policy on machines that are not domain-joined.[^sct] **macOS.** The macOS Security Compliance Project, a joint effort of NIST, NASA, DISA and others, takes the rules you choose and generates configuration profiles, compliance scripts and documentation; it supports CIS, NIST SP 800-53 and DISA STIG baselines.[^mscp]

**CIS-CAT.** CIS's own assessor. CIS-CAT Lite is free: "Use the unlimited scans available to you with CIS-CAT Lite, a free assessment tool, to evaluate the configurations of select technologies."[^cis-cat] CIS-CAT Pro Assessor comes with CIS SecureSuite membership.[^cis-cat] Use Lite only if the technology you run is among the "select" ones; otherwise the open-source tools above cover more.

### Maturity of the tools named (as of 2026-12)

Release dates are from each project's GitHub releases; "last push" is the latest commit to the default branch. None of these is archived unless stated.[^gh]

| Tool | What it is | License | Maintainer | Latest release | Last push |
|---|---|---|---|---|---|
| Lynis | Linux, macOS and BSD auditor | GPL-3.0 | CISOfy | 3.1.7 (2026-06-25) | 2026-11-20 |
| OpenSCAP | SCAP scanner (`oscap`) | LGPL-2.1 | OpenSCAP community | 1.4.6 (2026-10-22) | 2026-12-10 |
| ComplianceAsCode content | SCAP, Ansible and Bash rules | see repository | ComplianceAsCode community | v0.1.83 (2026-11-27) | 2026-12-19 |
| docker-bench-security | Docker host auditor | Apache-2.0 | Docker, Inc. | v1.6.1 (2023-12-20) | 2026-06-04 |
| kube-bench | CIS Kubernetes checks | Apache-2.0 | Aqua Security | v0.17.0 (2026-11-30) | 2026-12-14 |
| Prowler | Multi-cloud posture checks | Apache-2.0 | Prowler | 5.55.0 (2026-12-11) | 2026-12-19 |
| Steampipe | SQL over cloud APIs | AGPL-3.0 | Turbot | v2.6.0 (2026-12-08) | 2026-12-18 |
| Powerpipe | Benchmarks and dashboards | AGPL-3.0 | Turbot | v1.9.3 (2026-12-15) | 2026-12-18 |
| ScoutSuite | Multi-cloud auditor | GPL-2.0 | NCC Group | 5.14.0 (2024-05-10) | 2025-09-23 |
| mSCP | macOS rule generator | see LICENSE.md | NIST with partners | release_27.1 (2026-10-22) | 2026-12-17 |
| HardeningKitty | Windows hardening checker | MIT | Independent maintainers (scipag) | v.0.9.4 (2026-07-21) | 2026-07-21 |
| Ansible Lockdown (Ubuntu 22.04 CIS) | CIS remediation role | MIT | Ansible Lockdown community | 3.2.0 (2026-12-17) | 2026-12-17 |
| dev-sec ansible-collection-hardening | OS and SSH hardening roles | Apache-2.0 | dev-sec community | 11.0.0 (2026-10-05) | 2026-12-13 |

docker-bench-security has had no tagged release for three years; commits continue, and the CIS Benchmark it implements is two minor versions behind. Keep using it, with that caveat. ScoutSuite's last release is over two years old.

## Drift: a result is a photograph

A clean scan today proves nothing about next month. Treat drift as the problem to design for:

1. **Define the baseline in code.** Provisioning scripts, Ansible roles or an MDM profile are the baseline; a scan then verifies the code did its job.
2. **Scan on a schedule and on change.** Weekly for servers is plenty for a small team. Run it from CI after an image build, or from cron on the host.
3. **Keep the output.** Store the report with a date. A diff of two reports is the drift record.
4. **Alert on regressions only.** A rule that failed last week and fails today is a ticket; a new failure is an alert.
5. **Re-measure after big changes**: a new distribution release, a Benchmark update, a new cloud service.

## Accepting a deviation on purpose

Some rules will fail for good reason. The discipline that keeps this honest is a short record per exception, kept in the repository next to the scan configuration:

| Field | Example |
|---|---|
| Rule | The benchmark's rule id and title |
| Why not | The service or feature that needs it |
| Compensating control | What reduces the risk instead |
| Owner | A named person |
| Review date | No more than a year ahead |

Most tools support skipping a rule by id (Lynis in its profile, OpenSCAP by tailoring a profile, Prowler with a mute list). Use that, so the scan output stays clean and the exception stays visible in the repository. Exceptions without an owner and a review date become permanent by neglect.

## Perspectives

A benchmark score is useful to auditors and risky as a target for a team. One view treats a high score as the goal and applies every Level 1 and Level 2 recommendation. The other treats a benchmark as an input to a risk decision, accepting that a small team gets more safety from fixing exposure and patching than from the last twenty percent of a score. This knowledgebase takes the second view for a small team and the first where an auditor or contract requires a named profile.

## Further reading

- [Linux host hardening](linux_host_hardening.md), [container hardening](container_hardening.md), [cloud account baseline](cloud_account_baseline.md): the settings the tools above check.
- [Kubernetes security](kubernetes_security.md): the Kubernetes side, with kube-bench and kubescape in context.
- [Vulnerability prioritization](../vulnerability_management/vulnerability_prioritization.md): ranking findings, including exceptions with an owner and an expiry.

## References

[^cis-faq]: Center for Internet Security, *CIS Benchmarks FAQ*. https://www.cisecurity.org/cis-benchmarks/cis-benchmarks-faq (accessed 2026-12-19).
[^cis-list]: Center for Internet Security, *CIS Benchmarks* list of versions. https://www.cisecurity.org/cis-benchmarks (accessed 2026-12-19).
[^stig]: NIST CSRC, glossary entry *security technical implementation guide (STIG)*. https://csrc.nist.gov/glossary/term/security_technical_implementation_guide (accessed 2026-12-19).
[^sct]: Microsoft Learn, *Microsoft Security Compliance Toolkit Guide*. https://learn.microsoft.com/en-us/windows/security/operating-system-security/device-management/windows-security-configuration-framework/security-compliance-toolkit-10 (accessed 2026-12-19).
[^lynis-readme]: CISOfy, Lynis README. https://raw.githubusercontent.com/CISOfy/lynis/master/README.md (accessed 2026-12-19).
[^lynis-site]: CISOfy, *Lynis*. https://cisofy.com/lynis/ (accessed 2026-12-19).
[^lynis-docs]: CISOfy, *Lynis Installation and Usage Guide*, section "Integration with Lynis Enterprise". https://cisofy.com/documentation/lynis/ (accessed 2026-12-19).
[^oscap-manual]: OpenSCAP, *OpenSCAP User Manual*. https://static.open-scap.org/openscap-1.3/oscap_user_manual.html (accessed 2026-12-19).
[^oscap-readme]: OpenSCAP, README. https://raw.githubusercontent.com/OpenSCAP/openscap/main/README.md (accessed 2026-12-19).
[^cac]: ComplianceAsCode, README. https://raw.githubusercontent.com/ComplianceAsCode/content/master/README.md (accessed 2026-12-19).
[^dbs]: Docker, *docker-bench-security*. https://github.com/docker/docker-bench-security (accessed 2026-12-19).
[^gh-dbs]: GitHub API, `repos/docker/docker-bench-security/releases/latest` (v1.6.1, published 2023-12-20) (accessed 2026-12-19).
[^kube-bench]: Aqua Security, kube-bench README. https://raw.githubusercontent.com/aquasecurity/kube-bench/main/README.md (accessed 2026-12-19).
[^prowler-readme]: Prowler, README. https://raw.githubusercontent.com/prowler-cloud/prowler/master/README.md (accessed 2026-12-19).
[^prowler-pricing]: Prowler, *Pricing*. https://prowler.com/pricing (accessed 2026-12-19).
[^steampipe]: Turbot, *Steampipe*. https://steampipe.io/ (accessed 2026-12-19).
[^powerpipe]: Turbot, *Powerpipe*. https://powerpipe.io/ (accessed 2026-12-19).
[^steampipe-telemetry]: Steampipe documentation, *STEAMPIPE_TELEMETRY*. https://steampipe.io/docs/reference/env-vars/steampipe_telemetry (accessed 2026-12-19).
[^sechub]: AWS, *Introduction to AWS Security Hub CSPM*. https://docs.aws.amazon.com/securityhub/latest/userguide/what-is-securityhub.html (accessed 2026-12-19).
[^sechub-price]: AWS, *AWS Security Hub pricing*. https://aws.amazon.com/security-hub/pricing/ (accessed 2026-12-19).
[^scout]: NCC Group, ScoutSuite README. https://raw.githubusercontent.com/nccgroup/ScoutSuite/master/README.md (accessed 2026-12-19).
[^mscp]: NIST, macOS Security Compliance Project README. https://raw.githubusercontent.com/usnistgov/macos_security/main/README.md (accessed 2026-12-19).
[^cis-cat]: Center for Internet Security, *CIS-CAT Pro Assessor*. https://www.cisecurity.org/cybersecurity-tools/cis-cat-pro (accessed 2026-12-19).
[^gh]: GitHub API, `repos/OWNER/REPO` and `repos/OWNER/REPO/releases/latest` for each project in the table (accessed 2026-12-19).
