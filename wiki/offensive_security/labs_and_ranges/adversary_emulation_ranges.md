---
title: Adversary Emulation Ranges
summary: "How to build a network that mimics a target environment so a named adversary's behavior can be replayed against it and the defenders' detections measured: choosing the behaviors from ATT&CK, building only what those behaviors touch, adding telemetry, handling destructive techniques and VM-aware malware, and resetting between runs."
sensitivity: public
skills:
  - ../../../skills/offensive_security/labs_and_ranges/build_emulation_range/SKILL.md
external:
  - path: ../../../wiki/engineering/infrastructure/infrastructure_as_code.md
    by: author
    summary: >
      How declarative infrastructure code, state, plans and modules fit
      together in Terraform and OpenTofu; how a range is described and
      rebuilt as code.
last_verified: 2026-12-12
---

# Adversary Emulation Ranges

> **In short:** An emulation range is a lab built to look like a real environment closely enough that an adversary's published behavior can be replayed against it and the result measured by what the defensive tooling saw. Work backwards from the behaviors you will run (ATT&CK techniques): build only the systems those techniques act on, add the logging that proves detection, keep destructive steps reversible, and make the whole thing rebuildable.

Where a [vulnerable target](vulnerable_targets_and_images.md) teaches one technique and a [KoTH game](ctf_and_koth_platforms.md) is a contest, an emulation range exists to answer a defender's question: would we notice this? The method for choosing and mapping the adversary is in [threat intelligence and adversary emulation](../methodology/threat_intel_and_adversary_emulation.md) and the [emulate_adversary](../../../skills/offensive_security/methodology/emulate_adversary/SKILL.md) skill; this page is about the environment you run it in. The construction procedure is the [build_emulation_range](../../../skills/offensive_security/labs_and_ranges/build_emulation_range/SKILL.md) skill.

## Why a range at all

MITRE describes its Adversary Emulation Plans as "prototype documents of what can be done with publicly available threat reports and ATT&CK", whose purpose is "to allow defenders to more effectively test their networks and defenses by enabling red teams to more actively model adversary behavior, as described by ATT&CK."[^plans] The same page says the aim is analytics for ATT&CK behaviors rather than for one indicator or one tool.[^plans] A range lets a team rehearse such a plan, and prove their own tooling and detections work, before running anything in an engagement, and lets a defending team run it repeatedly while tuning.

## Start from the behaviors, not the network diagram

1. **List the techniques the scenario will run**, by ATT&CK ID, from the actor's reported behavior ([methodology](../methodology/threat_intel_and_adversary_emulation.md)).
2. **For each, ask what it acts on**: an endpoint operating system, a directory service, a mail path, a web application, a cloud account, a file share. Those are the systems the range needs; a range with more is slower to build and reset, and one with fewer cannot run the plan.
3. **Add what the defenders see with.** The measurement is detection, so the range needs the logging and security tooling the real environment has, or the result describes nothing. A range with no telemetry can only prove that techniques run.
4. **Match the real environment where it matters**: operating-system versions, domain structure, security-product configuration. Vagrant's multi-machine mode exists for this: it defines several machines in one Vagrantfile and is used for "[a]ccurately modeling a multi-server production topology".[^vagmulti] Describe the build in code so it is repeatable ([lab automation](lab_automation.md)).
5. **Build from a sanitized description, not from client material.** If the range imitates a client's environment, the structure comes from the engagement's agreed documentation; real hostnames, accounts, data and secrets stay out ([building practice environments](building_practice_environments.md#the-lab-is-also-an-authorization-question)).

These are design choices that follow from the goal, not rules from any one source.

## Tooling that automates the replay

MITRE's Caldera is "an adversary emulation platform designed to easily run autonomous breach-and-attack simulation exercises", also usable "to run manual red-team engagements or automated incident response", built on ATT&CK and originally developed at MITRE.[^caldera] It is one example of a tool that automates a replay inside a range. MITRE's APT3 plan also comes with a field manual that "breaks out command-by-command actions that the group is known to use", mapped to ATT&CK.[^plans] `3ndG4me`'s own emulation tooling (command-and-control frameworks and a ransomware emulator) belongs to the offensive_development subdomain and is covered in its emulation_tooling article; what matters for the range is where it runs and how it is contained.

## Behaviors that need special care

- **Destructive impact.** ATT&CK's "Data Encrypted for Impact" describes adversaries encrypting data "to interrupt availability to system and network resources", for ransomware or to destroy data.[^t1486] In a range this is run only with an emulator, on named test machines, with a snapshot to return to. Never use real ransomware, and see [safe malware handling](safe_malware_handling.md).
- **Malware that looks for the lab.** ATT&CK documents "Virtualization/Sandbox Evasion": adversaries check for artifacts of virtual machines or analysis tools, and "If the adversary detects a VME, they may alter their malware to disengage from the victim or conceal the core functions of the implant."[^t1497] A range built from VMs may therefore change how a sample behaves. If a technique appears to do nothing in the range, check whether it is declining to run before concluding it is blocked.
- **Egress.** An emulation that uses command and control needs a place to call back to. Provide it inside the range, not on the internet.

## Reset, run, measure

Take snapshots once the range is built and verified, restore before each run, and keep the log of what was run and when so it can be compared with what the defensive tooling recorded. Vagrant's snapshots restore "a point-in-time state of a guest machine",[^vagsnap] and for cloud ranges `terraform destroy` "deprovisions all objects managed by a Terraform configuration", which the documentation notes suits ephemeral infrastructure used for development.[^tfdestroy]

## References

[^plans]: MITRE, *Adversary Emulation Plans*, MITRE ATT&CK Resources. https://attack.mitre.org/resources/adversary-emulation-plans/ (accessed 2026-12-12).
[^vagmulti]: HashiCorp, *Multi-Machine*, Vagrant documentation. https://developer.hashicorp.com/vagrant/docs/multi-machine (accessed 2026-12-12).
[^caldera]: MITRE, *Welcome to the Apache Caldera (Incubating) documentation*. https://caldera.readthedocs.io/en/latest/ (accessed 2026-12-12).
[^t1486]: MITRE, *Data Encrypted for Impact, Technique T1486 - Enterprise*, MITRE ATT&CK. https://attack.mitre.org/techniques/T1486/ (accessed 2026-12-12).
[^t1497]: MITRE, *Virtualization/Sandbox Evasion, Technique T1497 - Enterprise*, MITRE ATT&CK. https://attack.mitre.org/techniques/T1497/ (accessed 2026-12-12).
[^vagsnap]: HashiCorp, *vagrant snapshot*, Vagrant documentation. https://developer.hashicorp.com/vagrant/docs/cli/snapshot (accessed 2026-12-12).
[^tfdestroy]: HashiCorp, *terraform destroy command reference*, Terraform documentation. https://developer.hashicorp.com/terraform/cli/commands/destroy (accessed 2026-12-12).
