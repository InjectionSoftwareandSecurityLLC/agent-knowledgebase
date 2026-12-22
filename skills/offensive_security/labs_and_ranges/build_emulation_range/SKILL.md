---
name: build_emulation_range
description: >
  Build an isolated range that imitates a real environment so an adversary's
  ATT&CK behavior can be replayed and detections measured: derive the systems
  from the techniques, add telemetry, contain malware and destructive steps,
  and make the range rebuildable. Use when preparing an adversary emulation
  or purple team exercise, or rehearsing a plan before running it live.
sensitivity: public
wiki:
  - ../../../../wiki/offensive_security/labs_and_ranges/adversary_emulation_ranges.md
  - ../../../../wiki/offensive_security/labs_and_ranges/safe_malware_handling.md
  - ../../../../wiki/offensive_security/labs_and_ranges/lab_automation.md
  - ../../../../wiki/offensive_security/methodology/threat_intel_and_adversary_emulation.md
external:
  - path: ../../../../wiki/engineering/infrastructure/infrastructure_as_code.md
    by: author
    summary: >
      Declarative infrastructure with Terraform and OpenTofu: how a range
      is described and rebuilt as code.
---

# Build an Emulation Range

**Use this when:** an emulation or purple team exercise needs an environment to rehearse in, or a defending team wants to replay an actor's behavior and see what their tooling catches. Pair it with [emulate_adversary](../../methodology/emulate_adversary/SKILL.md), which chooses the actor and writes the scenario; this skill builds the place it runs.

## Rules
- **Only on infrastructure you own or are authorized to use, isolated from every real network.** If the range imitates a client's environment, build it from the structure the engagement agreed to share, and never from the client's real hostnames, accounts, data or secrets ([work_within_scope](../../methodology/work_within_scope/SKILL.md)).
- Nothing runs against the client's real systems from this skill; promotion to the live engagement is a separate decision made against scope and the rules of engagement.
- Destructive behaviors (encryption, wiping) are emulated with an emulator on named test machines, never real malware, with a snapshot to return to.
- No route from the range to the internet. Command and control the scenario needs is hosted inside the range.
- The range is built from files and rebuildable; nothing is configured by hand without writing it back.

## Steps
1. **Get the technique list** from the scenario: ATT&CK technique IDs and the actor's reported order of use.
2. **Derive the systems.** For each technique, name what it acts on (endpoint OS, directory service, mail path, web application, cloud account, share). The union is the range's inventory.
3. **Add telemetry.** The client's logging and security tooling, or the closest equivalent: the result is what it records. Decide where logs go (inside the range).
4. **Match fidelity where it matters:** OS versions, domain layout, product configuration. Use the engagement's sanitized description.
5. **Choose the network:** an internal or host-only network for VMs; an `internal` Compose network for containers; no bridged adapters. Put attacker infrastructure and the emulation orchestrator (for example MITRE's Caldera) inside it.
6. **Describe it as code:** a multi-machine Vagrantfile, Compose files, or Terraform for cloud ranges. Run the exposure check from [lab_automation](../../../../wiki/offensive_security/labs_and_ranges/lab_automation.md). Version control the files.
7. **Build, verify, snapshot.** Confirm each technique's target exists and is reachable from the attacker side, and that telemetry arrives.
8. **Dry run** the scenario. Record which techniques ran, which did nothing, and why; remember that samples may detect virtual machines and change behavior.
9. **Run and measure.** Restore the snapshot before each run; log technique, time, source and target; compare with what the detection tooling recorded; map results back to ATT&CK.
10. **Tear down** with `vagrant destroy` and `terraform destroy`, and delete range-only credentials and artifacts.

## Decisions
- If the range will run live or emulated malware → follow the containment layers in the paired safe-malware wiki article: VM, closed network, snapshot first, restore after.
- If a technique cannot be run safely in the lab → record it as not tested and why.
- If detection results will be shared outside the team → strip anything derived from client material first.
- If unsure → grill the maintainer.
