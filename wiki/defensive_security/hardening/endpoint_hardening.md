---
title: Endpoint Hardening
summary: "How a small team secures laptops and workstations across macOS, Windows and Linux: full-disk encryption, MDM options (Fleet, Intune, Jamf Pro, Iru), removing local admin rights, OS and browser hardening, Windows ASR and LAPS, macOS tooling, and a lost-device procedure."
sensitivity: public
skills:
  - ../../../skills/defensive_security/hardening/harden_endpoints/SKILL.md
external: []
last_verified: 2026-12-21
---

# Endpoint Hardening

> **In short:** Every developer and operator laptop holds source code, browser sessions, SSH keys and access to production. Turn on full-disk encryption with escrowed recovery keys, take daily users out of local administrator accounts, enforce OS and browser updates, restrict browser extensions to an allowlist, and enroll machines in an MDM so you can prove settings and wipe a lost laptop.

Servers sit behind firewalls; laptops travel through coffee shops, airports and home Wi-Fi, and they carry the credentials that unlock everything else. A small team does not need heavy enterprise endpoint suites on day one, because the operating system already ships disk encryption, application control and firewalling. What turns those features into a reliable baseline is managing them centrally and auditing that they stay on ([hardening benchmarks and auditing](hardening_benchmarks_and_auditing.md)).

## Full-disk encryption and recovery keys

Disk encryption turns a stolen powered-off laptop into locked storage instead of a data breach. Every modern OS provides it out of the box, and the operational trap is the same on all three: encrypting the disk without escrowing the recovery key means a forgotten password locks the team out of its own hardware.

| Platform | Built-in encryption | Hardware backing and key escrow |
|---|---|---|
| macOS | FileVault | On Apple silicon and T2 Macs, key handling stays in the Secure Enclave; escrow the personal or institutional recovery key in your MDM.[^filevault] |
| Windows | BitLocker | Uses AES-XTS or AES-CBC (128-bit or 256-bit) with UEFI Secure Boot and TPM; back up recovery keys to Microsoft Entra ID, Active Directory or your MDM.[^bitlocker] |
| Linux | LUKS via `cryptsetup` | Standard Linux on-disk encryption format on top of `dm-crypt`; enable at OS install time and store a copy of the recovery passphrase in the team vault.[^luks] |

FileVault is designed to protect data on a lost or stolen Mac by making volumes unreadable without valid credentials, and on Apple silicon or T2 Macs, "all FileVault key handling occurs in the Secure Enclave."[^filevault] BitLocker similarly protects against exposure from lost or stolen devices and integrates with Group Policy or Intune.[^bitlocker] On Linux laptops, "LUKS is the standard for Linux disk encryption."[^luks] Enabling LUKS after installation requires wiping or shrinking partitions, so make it a day-one provisioning rule.

## Device management (MDM)

Once a team passes two or three laptops, checking settings by hand fails. A Mobile Device Management (MDM) or endpoint management tool pushes configuration profiles, enforces disk encryption and OS updates, collects inventory and issues remote lock or wipe commands when hardware disappears. Apple's deployment guide notes that MDM lets a team configure devices, monitor compliance and remotely lock or wipe lost hardware, and that automated enrollment (Apple Business Manager or Windows Autopilot) prevents users from simply removing the management profile.[^apple-mdm][^intune]

How to choose by team size and fleet mix:

- **Cross-platform, open-source and small-team budget:** **Fleet** (`fleetdm/fleet`) is built on `osquery` and manages macOS, Windows and Linux from one server, with GitOps YAML configuration and built-in CIS benchmarks for macOS and Windows.[^fleet-readme] Its core platform is free ($0 per host, MIT Expat for the open-source codebase), while MDM enforcement features such as enforcing disk encryption, enforcing OS updates and sending remote lock or wipe commands sit in the paid Premium tier ($7.00 per host per month billed annually), and proprietary enterprise code lives under `ee/`.[^fleet-license][^fleet-pricing]
- **Microsoft 365 / Windows-heavy teams:** **Microsoft Intune** is a "cloud-based endpoint management service that secures and manages your organization's devices and apps", supporting Windows, macOS, Linux, iOS and Android without on-premises servers.[^intune] It integrates natively with BitLocker, Windows LAPS and Attack Surface Reduction rules, and requires a paid Microsoft Intune or Microsoft 365 plan.
- **Apple-only teams wanting commercial polish:** **Jamf Pro** and **Iru** (formerly **Kandji** — Kandji rebranded its platform to Iru) focus on Apple management with zero-touch enrollment and compliance templates; both are commercial SaaS products priced per device.[^jamf][^kandji]
- **Self-hosted visibility without full MDM:** **osquery** on its own "exposes an operating system as a high-performance relational database" so you can query running processes, installed extensions and disk-encryption state with SQL across Linux, macOS and Windows, though it reads state rather than pushing MDM profiles.[^osquery]

### Maturity of the tools named (as of 2026-12)

Release dates and last-push dates come from each open-source project's GitHub repository; none of these is archived.[^gh]

| Tool | What it is | License | Maintainer | Latest release | Last push |
|---|---|---|---|---|---|
| Fleet | Cross-platform MDM and osquery manager | MIT Expat (core); proprietary (`ee/`) | Fleet Device Management | fleet-v5.0.1 (2026-12-19) | 2026-12-21 |
| osquery | SQL endpoint instrumentation agent | Apache-2.0 or GPL-2.0 | Linux Foundation / osquery community | 5.24.1 (2026-10-29) | 2026-12-21 |
| LuLu | macOS outbound application firewall | GPL-3.0 | Objective-See | v4.6.0 (2026-11-27) | 2026-12-04 |
| BlockBlock | macOS persistence monitor | GPL-3.0 | Objective-See | v2.5.2 (2026-09-14) | 2026-09-14 |
| KnockKnock | macOS persistent software scanner | GPL-3.0 | Objective-See | v4.1.0 (2026-09-15) | 2026-09-15 |
| OverSight | macOS camera and mic monitor | GPL-3.0 | Objective-See | v2.4.0 (2024-09-24) | 2024-09-24 |
| Santa | macOS binary and file execution control | Apache-2.0 | North Pole Security | 2026.10 (2026-11-24) | 2026-11-24 |

Note OverSight's release age: its latest release and push were in September 2024, over two years before 2026-12, while LuLu, BlockBlock and KnockKnock all saw releases in late 2026.

## Standard users, LAPS and updates

Running daily work in an administrator account lets any malicious script, browser exploit or trojanized package change system settings and disable security controls.

- **Separate daily users from admin:** Give each person a standard (non-admin) account for daily work, and keep local administration either behind a separate break-glass account or an MDM elevation workflow.
- **Rotate local admin passwords with Windows LAPS:** Shared local administrator passwords across Windows laptops let an attacker move laterally once one machine is compromised. Windows LAPS exists "to regularly rotate and manage local administrator account passwords", storing unique passwords per device in Microsoft Entra ID or Active Directory (note that a hybrid-joined device can back up to one or the other, not both).[^laps]
- **Enforce OS updates with deadlines:** Automatic download without a forced restart leaves kernel and browser fixes unapplied for weeks. Configure MDM or OS update policies with a short grace period (for example, 7 days for routine patches and 48 hours for exploited vulnerabilities; see [vulnerability prioritization](../vulnerability_management/vulnerability_prioritization.md)).

## Windows-specific protections

Windows ships three native controls that stop common workstation compromises without extra licensing:

- **Attack Surface Reduction (ASR) rules:** Microsoft Defender's ASR rules block risky behaviors such as Office applications spawning child processes, obfuscated scripts and credential dumping from LSASS. "Microsoft recommends Block mode for the standard protection rules, and initial testing in Audit mode for other ASR rules before activating them in Block or Warn mode."[^asr] Starting everything in Block mode without testing Audit mode (Event IDs 1122, 1125, 1132 and 1134) can break legitimate line-of-business scripts.[^asr]
- **Credential Guard:** "Credential Guard uses hardware-backed, Virtualization-based security (VBS) to protect against credential theft", isolating NTLM hashes and Kerberos TGTs from the rest of the OS so even local admin malware struggles to extract them from LSA.[^credguard]
- **Application control:** App Control for Business (formerly WDAC) enforces code-signing and hash rules across the machine as a servicing-supported security boundary, whereas AppLocker is a lighter rule mechanism that Microsoft notes does not meet its servicing criteria for a security feature.[^wdac]

## macOS-specific protections

macOS relies on **Gatekeeper**, which verifies that downloaded apps and installers come from an identified developer, are notarized by Apple and have not been altered, and **FileVault** for volume encryption.[^gatekeeper][^filevault] Keep System Integrity Protection (SIP) and Gatekeeper enabled; never disable them globally to run an unsigned tool.

For teams wanting extra visibility or control on macOS:

- **LuLu** is a free, open-source outbound firewall from Objective-See that alerts on and blocks unknown outgoing network connections from apps.[^lulu]
- **BlockBlock** monitors persistence locations (LaunchAgents, LaunchDaemons, login items) via Apple's Endpoint Security Framework and alerts when new persistent software is installed.[^blockblock]
- **KnockKnock** scans a Mac for persistently installed software on demand.[^knockknock] **Confidentiality warning:** by default, "If the item is an executable binary, KnockKnock automatically queries VirusTotal with a hash of the binary in order to retrieve any information", and it offers an option to upload unrecognized binaries to VirusTotal.[^knockknock] Do not run KnockKnock against machines holding proprietary unsigned binaries if sending hashes or files to VirusTotal violates policy.
- **Santa** (`northpolesec/santa`) is a macOS binary and file access authorization system that logs executions in monitor mode or enforces an allowlist/blocklist in lockdown mode.[^santa]

## Browser hardening and extension control

For a SaaS or engineering team, the browser is where admin consoles, source hosting, cloud portals and password managers are open all day. A single malicious browser extension can read page DOMs and session cookies across every logged-in tab.

Manage Chrome, Edge and Firefox through OS policy files or MDM rather than trusting manual clicks:

- **Block all extensions by default, then allowlist:** In Chrome and Microsoft Edge, set `ExtensionInstallBlocklist` to `*` (block all) and list approved extension IDs under `ExtensionInstallAllowlist` (or combine both in Chrome's `ExtensionSettings` policy).[^chrome-ext][^edge-policy]
- **Disable built-in browser password saving** when the team uses a dedicated password manager ([phishing-resistant authentication](../identity_and_access/phishing_resistant_authentication.md)), and keep automatic browser updates turned on.
- **Keep Safe Browsing / SmartScreen enabled** and block unsigned or sideloaded extensions.

A quick Python check can verify a Chrome or Edge managed-policy JSON file before pushing it to laptops:

<!-- check: run -->
```python
import json

POLICY = json.loads("""
{
  "ExtensionInstallBlocklist": ["*"],
  "ExtensionInstallAllowlist": ["nngceckbapebfimnlniiiahkandclblb"],
  "PasswordManagerEnabled": false
}
""")

def check_browser_policy(policy):
    issues = []
    if "*" not in policy.get("ExtensionInstallBlocklist", []):
        issues.append("ExtensionInstallBlocklist must contain '*'")
    if not policy.get("ExtensionInstallAllowlist"):
        issues.append("ExtensionInstallAllowlist is empty (no extensions approved)")
    if policy.get("PasswordManagerEnabled", True) is not False:
        issues.append("Built-in PasswordManagerEnabled should be false")
    return issues

print(check_browser_policy(POLICY) or "ok")
```

Output:

<!-- check: output -->
```
ok
```

## Lost or stolen device process

Speed matters more than cleverness when a laptop goes missing in a taxi or hotel:

1. **Trigger MDM remote lock (or wipe)** immediately; if the disk was encrypted and the screen locked, a remote lock prevents reuse while preserving forensics if recovered.
2. **Revoke active sessions and tokens** for that person and device: SSO/IdP sessions, GitHub SSH/GPG keys and PATs, Tailscale node authorization ([zero trust architecture](../identity_and_access/zero_trust_architecture.md)), cloud CLI sessions and password-manager sessions.
3. **Confirm encryption status** in MDM inventory (last check-in showing FileVault, BitLocker or LUKS active). If the disk was *not* encrypted, treat every secret, `.env` file and repository on the machine as compromised and rotate them under [account compromise response](../../../skills/defensive_security/incident_response/respond_to_account_compromise/SKILL.md).
4. **Rotate the escrowed recovery key** if the device is later recovered and returned to service.

## Perspectives

**Lightweight baseline versus managed MDM/EDR.** One view for teams of two to five developers is to enforce FileVault/BitLocker/LUKS, standard user accounts, browser extension allowlists and automatic updates via a setup script and periodic `osquery` or [audit checks](hardening_benchmarks_and_auditing.md), avoiding MDM licensing cost until headcount grows. The other view is that without MDM, you cannot prove encryption was on at the moment a laptop was stolen and cannot issue a remote wipe. This knowledgebase treats native OS controls plus a documented checklist as the minimum floor, and MDM (starting with Fleet or Intune) as mandatory as soon as laptops hold customer data or travel outside direct control.

## Further reading

- [Hardening Benchmarks and Configuration Auditing](hardening_benchmarks_and_auditing.md): measuring laptops with CIS Benchmarks, mSCP and Policy Analyzer.
- [Phishing-Resistant Authentication and Admin Accounts](../identity_and_access/phishing_resistant_authentication.md): protecting the accounts accessed from those endpoints.
- [Zero Trust Architecture](../identity_and_access/zero_trust_architecture.md): keeping user devices separated from production over a mesh VPN.

## References

[^filevault]: Apple Inc., *Intro to FileVault*, Apple Platform Deployment, September 17, 2026. https://support.apple.com/guide/deployment/intro-to-filevault-dep82064ec40/web (accessed 2026-12-21).
[^bitlocker]: Microsoft, *BitLocker device encryption*, Microsoft Learn. https://learn.microsoft.com/en-us/windows/security/operating-system-security/data-protection/bitlocker/ (accessed 2026-12-21).
[^luks]: cryptsetup project, *README* (`cryptsetup` and LUKS). https://gitlab.com/cryptsetup/cryptsetup/-/raw/main/README.md (accessed 2026-12-21).
[^apple-mdm]: Apple Inc., *Intro to device management*, Apple Platform Deployment. https://support.apple.com/guide/deployment/intro-to-mdm-profiles-depc0aadd3fe/web (accessed 2026-12-21).
[^intune]: Microsoft, *What is Microsoft Intune?*, Microsoft Learn. https://learn.microsoft.com/en-us/intune/intune-service/fundamentals/what-is-intune (accessed 2026-12-21).
[^fleet-readme]: Fleet Device Management, *Fleet README*. https://raw.githubusercontent.com/fleetdm/fleet/main/README.md (accessed 2026-12-21).
[^fleet-license]: Fleet Device Management, *LICENSE*. https://raw.githubusercontent.com/fleetdm/fleet/main/LICENSE (accessed 2026-12-21).
[^fleet-pricing]: Fleet Device Management, *Pricing*. https://fleetdm.com/pricing (accessed 2026-12-21).
[^jamf]: Jamf, *Jamf Pro*. https://www.jamf.com/products/jamf-pro/ (accessed 2026-12-21).
[^kandji]: Iru (formerly Kandji), *Kandji Device Management and Security | Now Iru*. https://www.kandji.io/ (accessed 2026-12-21).
[^osquery]: osquery project, *README*. https://raw.githubusercontent.com/osquery/osquery/master/README.md (accessed 2026-12-21).
[^gh]: GitHub API, `repos/OWNER/REPO` and `repos/OWNER/REPO/releases/latest` for each project in the table (accessed 2026-12-21).
[^laps]: Microsoft, *Windows LAPS Overview: Manage Admin Passwords*, Microsoft Learn. https://learn.microsoft.com/en-us/windows-server/identity/laps/laps-overview (accessed 2026-12-21).
[^asr]: Microsoft, *ASR rules overview*, Microsoft Learn. https://learn.microsoft.com/en-us/defender-endpoint/attack-surface-reduction (accessed 2026-12-21).
[^credguard]: Microsoft, *Credential Guard*, Microsoft Learn. https://learn.microsoft.com/en-us/windows/security/identity-protection/credential-guard/ (accessed 2026-12-21).
[^wdac]: Microsoft, *App Control and AppLocker Overview*, Microsoft Learn. https://learn.microsoft.com/en-us/windows/security/application-security/application-control/windows-defender-application-control/wdac-and-applocker-overview (accessed 2026-12-21).
[^gatekeeper]: Apple Inc., *Gatekeeper and runtime protection in macOS*, Apple Platform Security. https://support.apple.com/guide/security/gatekeeper-and-runtime-protection-sec5599b66df/web (accessed 2026-12-21).
[^lulu]: Objective-See, *LuLu*. https://objective-see.org/products/lulu.html (accessed 2026-12-21).
[^blockblock]: Objective-See, *BlockBlock*. https://objective-see.org/products/blockblock.html (accessed 2026-12-21).
[^knockknock]: Objective-See, *KnockKnock*. https://objective-see.org/products/knockknock.html (accessed 2026-12-21).
[^santa]: North Pole Security, *Santa README*. https://raw.githubusercontent.com/northpolesec/santa/main/README.md (accessed 2026-12-21).
[^chrome-ext]: Google, *Set Chrome app and extension policies (Linux)*, Chrome Enterprise and Education Help. https://support.google.com/chrome/a/answer/7517525 (accessed 2026-12-21).
[^edge-policy]: Microsoft, *Microsoft Edge Browser Policy Documentation*, Microsoft Learn. https://learn.microsoft.com/en-us/deployedge/microsoft-edge-policies (accessed 2026-12-21).
