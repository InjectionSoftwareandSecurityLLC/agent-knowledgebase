---
name: deploy_drop_device
description: >
  Plant a covert drop box or implant on-site during an authorized physical
  assessment to bridge physical access into a standing network foothold.
  Use when a drop device is an in-scope deliverable of a physical
  assessment's technical handoff.
sensitivity: public
wiki:
  - ../../../../wiki/offensive_security/physical/covert_devices_and_drop_boxes.md
external:
  - path: ../../../../wiki/offensive_security/c2_and_infrastructure/README.md
    by: author
    summary: >
      The callback infrastructure (C2, redirectors, tunneling) a deployed
      drop device hands off to once it has network access.
---

# Deploy Drop Device

**Use this when:** a physical assessment's scope includes leaving a device on-site to establish a network foothold after the physical visit ends.

## Rules
- **The device, its retrieval or wipe plan, and a client point of contact who knows it exists are named in the written scope before deployment.** A drop device is a liability if it isn't accounted for — deploying one outside what the scope names is unauthorized regardless of engagement intent.
- **The device's job stops at the foothold.** It establishes access; it is not where the rest of the technical assessment runs. Hand off to the engagement's C2/infrastructure as soon as the foothold is confirmed.
- **Concealment and a self-protection plan are part of the deployment, not optional extras.** A device found by the client's own staff mid-engagement should fail safe (wipe local configuration) rather than expose the callback infrastructure.
- **Remote access runs over an encrypted, authenticated channel** (e.g. a reverse tunnel with key-based auth, wrapped in TLS) — never a plaintext or password-only connection back to the testing infrastructure.

## Steps
1. Confirm the device, its physical placement options, and its retrieval/wipe plan are named in the engagement's written scope, with a client contact aware of its existence.
2. Choose hardware for the placement: small single-board computers (e.g. Raspberry Pi-class) traded off for concealability vs. capability, with dual network interfaces where in-line placement is needed.
3. Pre-configure the callback channel before deployment — a reverse tunnel (e.g. autossh) wrapped in TLS (e.g. stunnel) with key-based authentication, pointed at the engagement's own infrastructure (the `c2_and_infrastructure` subdomain's redirector/tunneling tooling).
4. Configure a self-protection trigger appropriate to the device (e.g. wiping local configuration if tamper or removal is detected).
5. Place the device during the authorized physical visit, consistent with the covert-entry plan ([attempt_covert_entry](../attempt_covert_entry/SKILL.md)).
6. Confirm callback and hand off access to the engagement's technical team; treat the device as the end of the physical workstream's job, not the start of a parallel one.
7. At engagement end, retrieve or remotely wipe the device per the plan agreed in step 1, and confirm with the client contact that it's accounted for.

## Decisions
- If the scope doesn't name a specific retrieval/wipe plan → resolve that with the client before deployment, not after.
- If the device is discovered mid-engagement by client staff → treat it as a legitimate finding, trigger the self-protection plan if configured, and notify the client contact per the communication plan.
- If the callback channel can't be confirmed working before the team leaves the site → don't consider the foothold established; plan a return visit or an alternate method rather than leaving an unverified device behind.
- If unsure → grill the maintainer.
