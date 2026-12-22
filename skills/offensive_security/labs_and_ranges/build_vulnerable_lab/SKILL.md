---
name: build_vulnerable_lab
description: >
  Stand up an isolated lab of deliberately vulnerable targets (container images
  or Vagrant boxes) with attacker and analyst workstations, snapshots and a
  clean teardown. Use when you need somewhere to practise a technique, test a
  tool, or rebuild a target before an engagement.
sensitivity: public
wiki:
  - ../../../../wiki/offensive_security/labs_and_ranges/building_practice_environments.md
  - ../../../../wiki/offensive_security/labs_and_ranges/vulnerable_targets_and_images.md
  - ../../../../wiki/offensive_security/labs_and_ranges/lab_automation.md
external:
  - path: ../../../../wiki/engineering/infrastructure/containers_and_images.md
    by: author
    summary: >
      How container images and runtimes work and how to run them safely;
      the base for container targets.
  - path: ../../../../wiki/engineering/infrastructure/infrastructure_as_code.md
    by: author
    summary: >
      Declarative infrastructure with Terraform and OpenTofu: plans, state
      and modules, for lab builds that live in the cloud.
---

# Build a Vulnerable Lab

**Use this when:** you need practice or test targets you own. Scope: your own hardware or infrastructure you are authorized to use; not for reproducing a client's environment (use [build_emulation_range](../build_emulation_range/SKILL.md)).

## Rules
- **Only on systems and accounts you own or are authorized to use, and never pointed at anything outside the lab.** Anything built from a client's configuration, data or credentials needs that engagement's scope and rules of engagement ([work_within_scope](../../methodology/work_within_scope/SKILL.md)); client data does not enter a lab.
- Isolate first. Default to a host-only or internal network. Bridged networks, published container ports and open cloud rules are chosen, not inherited.
- Describe the lab in files and keep them in version control. Pin every image tag and box version.
- Take a clean snapshot before the first session and restore it after each one.
- Change nothing about a target's default credentials; change the credentials of your attacker workstation.
- Read a target's compose file, Dockerfile or box notes before running it.
- Destroy what you built when finished, and say what remains (boxes, images, state files).

## Steps
1. State the goal: which technique or tool, which targets, how many players.
2. **Pick targets.** Containers: a folder from `vulndocker` (one folder per application or CVE, started with `docker-compose up -d`, stopped with `docker-compose down`; most expose port 80, so check ports). VMs: a Vagrant box, or a set modelled on Sample-Propane-Environment. Keep a note of the source of each (vulndocker credits Vulhub).
3. **Pick workstations.** Attacker: the `VagrantSec` Kali Vagrantfile (`kalilinux/rolling`); analyst: its FlareVM Vagrantfile. Change the stock Kali root password and move to SSH keys.
4. **Choose the network.** VMs: a Vagrant `private_network` (host-only by default on VirtualBox) or `virtualbox__intnet`. Containers: bind published ports to `127.0.0.1` or put the stack on a Compose network with `internal: true`. Use a bridged `public_network` only for a LAN event where others must reach the boxes, and tell everyone on that LAN.
5. **Write the files** (Vagrantfile, compose files, or Terraform). Run the exposure check from [lab_automation](../../../../wiki/offensive_security/labs_and_ranges/lab_automation.md) over them.
6. **Build** (`vagrant up`, `docker-compose up -d`, or `terraform plan` then `apply`). Confirm each target answers from the attacker machine and from nowhere else.
7. **Snapshot** every VM (`vagrant snapshot save <vm> <name>`). For containers, the reset is down then up, removing any state volume.
8. **Practise.** Log what you ran so the session can be repeated.
9. **Reset or tear down.** Restore the snapshot, or `vagrant destroy` (then `vagrant box remove` if you want the host clean), `docker-compose down`, or `terraform destroy`. Remove the state file only after destroy.

## Decisions
- If the target will be reachable by others → treat it as exposed: restrict by address, set a rule sheet, destroy it when the event ends.
- If a target is cloud-hosted → check the provider's policy on vulnerable or attack workloads first, and scope network rules to known addresses.
- If the lab will run live malware → add the containment steps in [build_emulation_range](../build_emulation_range/SKILL.md).
- If a competition is the goal → [stand_up_koth](../stand_up_koth/SKILL.md).
- If unsure → grill the maintainer.
