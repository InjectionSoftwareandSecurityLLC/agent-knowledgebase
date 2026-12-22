---
name: harden_endpoints
description: >
  Harden team laptops and workstations across macOS, Windows and Linux:
  full-disk encryption with escrowed recovery keys, MDM enrollment, standard
  daily user accounts, OS/browser updates, extension allowlists, Windows LAPS
  and ASR rules, macOS protections, and lost-device response. Use when
  onboarding laptops, choosing an MDM, or handling a lost device.
sensitivity: public
wiki:
  - ../../../../wiki/defensive_security/hardening/endpoint_hardening.md
external: []
---

# Harden Endpoints

**Use this when:** provisioning team laptops or workstations, setting up or reviewing an MDM baseline, or responding to a lost device.

## Rules
- Full-disk encryption on every endpoint (FileVault on macOS, BitLocker on Windows, LUKS on Linux), with recovery keys escrowed to MDM or the team vault.
- Daily work runs under a standard (non-administrator) user account; local admin passwords on Windows rotate via Windows LAPS.
- Enforce OS and browser updates with a reboot deadline; never disable SIP or Gatekeeper on macOS.
- Manage browsers by policy: block all extensions (`*`) and allowlist approved IDs; turn off built-in browser password saving.
- Windows ASR rules start in Audit mode for rules that affect line-of-business scripts before switching to Block; enable Credential Guard.
- On macOS, never run KnockKnock against machines with proprietary unsigned binaries without disabling or approving VirusTotal hash/file lookups.
- Never allow production access directly from laptops without a mesh VPN ([zero_trust_access](../../identity_and_access/zero_trust_access/SKILL.md)).

## Tools

| Need | Default | Alternatives | Notes |
|---|---|---|---|
| Cross-platform MDM | Fleet | Microsoft Intune (Windows/M365 shops); Jamf Pro or Iru (formerly Kandji) for Apple-only | Fleet core MIT Expat ($0/host); encryption/OS-update enforcement & remote wipe need Fleet Premium ($7/host/mo) or commercial MDM |
| Endpoint visibility (no MDM) | `osquery` | Fleet free tier | Apache-2.0 or GPL-2.0; free, self-hosted; read-only SQL queries, cannot push settings |
| macOS host firewall & persistence | LuLu + BlockBlock | Santa (North Pole Security) for binary allowlisting; built-in Gatekeeper alone | GPL-3.0 (Objective-See) / Apache-2.0 (Santa); free, local; avoid KnockKnock VirusTotal uploads on sensitive hosts; OverSight unupdated since 2024 |
| Windows host hardening | Built-in BitLocker + Windows LAPS + Defender ASR + Credential Guard | App Control for Business (WDAC) for signed-binary allowlisting | Built into Windows; Intune or AD Group Policy for central management |

## Steps
1. Enable full-disk encryption at OS install/setup and verify recovery key escrow (MDM, Entra ID/AD, or vault).
2. Enroll devices into MDM (Fleet, Intune, Jamf Pro or Iru) via automated enrollment where available.
3. Create standard daily user accounts; remove standing local admin rights and enable Windows LAPS.
4. Push OS auto-update policies with reboot deadlines and browser extension allowlist policies (`ExtensionInstallBlocklist: ["*"]` + `ExtensionInstallAllowlist`).
5. On Windows, enable Credential Guard and standard ASR rules in Block mode (Audit first for custom script rules).
6. On macOS, keep FileVault, Gatekeeper and SIP active; add LuLu/BlockBlock or Santa if extra visibility is needed.
7. For a lost or stolen laptop: trigger MDM remote lock/wipe, revoke SSO/GitHub/Tailscale/cloud sessions, verify disk encryption check-in, and if unencrypted rotate all local secrets ([respond_to_account_compromise](../../incident_response/respond_to_account_compromise/SKILL.md)).

## Decisions
- If the team is 2–5 developers without MDM budget → use Fleet free tier + `osquery` checks and a documented setup checklist; add MDM enforcement as soon as laptops carry customer data.
- If a laptop is recovered after a lost-device report → rotate its escrowed recovery key and re-verify compliance before reconnecting.
- If unsure → grill the maintainer.
