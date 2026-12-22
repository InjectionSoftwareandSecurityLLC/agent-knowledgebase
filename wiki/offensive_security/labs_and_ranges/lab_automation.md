---
title: Lab Automation
summary: "Using Vagrant, Docker Compose and Terraform to stand a lab up from files and tear it down completely: the up, snapshot, restore and destroy loop for each tool, what each does not clean up, and a small linter for the exposure mistakes labs tend to ship with."
sensitivity: public
skills:
  - ../../../skills/offensive_security/labs_and_ranges/build_vulnerable_lab/SKILL.md
  - ../../../skills/offensive_security/labs_and_ranges/stand_up_koth/SKILL.md
  - ../../../skills/offensive_security/labs_and_ranges/build_emulation_range/SKILL.md
external:
  - path: ../../../wiki/engineering/infrastructure/infrastructure_as_code.md
    by: author
    summary: >
      Terraform and OpenTofu in general: the init, plan and apply loop,
      what state holds and why it must be guarded, and modules.
  - path: ../../../wiki/engineering/infrastructure/compose_and_local_stacks.md
    by: author
    summary: >
      Defining and running multi-container stacks locally with Compose.
  - path: ../../../wiki/engineering/infrastructure/configuration_management.md
    by: author
    summary: >
      Configuring hosts from code (including Salt and similar tools) so
      machines can be rebuilt rather than repaired.
last_verified: 2026-12-12
---

# Lab Automation

> **In short:** A lab described in files can be built in one command, reset to a known state in another, and destroyed completely when the exercise ends. Vagrant does this for virtual machines, Docker Compose for containers and Terraform for cloud resources. For each, learn the full loop (up, snapshot, restore, destroy) and what the destroy step leaves behind.

The general method (declarative infrastructure, state, plans, modules) is engineering's: see [infrastructure as code](../../engineering/infrastructure/infrastructure_as_code.md), [Compose and local stacks](../../engineering/infrastructure/compose_and_local_stacks.md) and [configuration management](../../engineering/infrastructure/configuration_management.md). This page is only what is particular to labs: they are deliberately insecure, short-lived and rebuilt constantly.

## Vagrant: virtual machines

A Vagrantfile describes the machines and how to configure them, and is meant to be committed to version control so anyone can run `vagrant up`.[^vagfile] `config.vm.define` puts several machines in one file.[^vagmulti] The loop:

| Step | Command | Notes |
|---|---|---|
| Build | `vagrant up` | Builds the machines the Vagrantfile describes |
| Save a clean state | `vagrant snapshot save [vm-name] NAME` | Not supported by every provider[^vagsnap] |
| Return to it | `vagrant snapshot restore [vm-name] NAME` | Restores the named snapshot[^vagsnap] |
| Throw away | `vagrant destroy` | Stops the machine and destroys the resources created for it[^vagdestroy] |

Do not mix the stack-style `snapshot push` and `pop` with named `save` and `restore`: Vagrant's documentation calls mixing them unsafe.[^vagsnap] Two traps: `vagrant destroy` "does not remove a box that may have been installed on your computer during vagrant up", so `vagrant box remove` is the extra step that returns the host to its original state,[^vagdestroy] and a machine definition can pin a box version, as the Injection org's sample environment does, so a rebuild is the same lab as last time.[^spe] Sample-Propane-Environment wraps the loop in three small scripts that run the snapshot, restore and delete command once per machine.[^spe]

## Docker Compose: containers

A Compose file defines the targets; `docker-compose up -d` in a folder starts them and `docker-compose down` in the same folder stops them, as the vulndocker README instructs.[^vd] Everything in a container lab is a decision about ports and networks: published ports are reachable from outside the host unless bound to the loopback address, and a network marked `internal` has no external route.[^dockerpub][^composenet] Compose is not a snapshot tool, so a reset is down and up again, plus removing any volume that holds the target's state.

## Terraform: cloud labs

Terraform describes cloud resources; `terraform destroy` "deprovisions all objects managed by a Terraform configuration", and the documentation points out that Terraform is sometimes used for ephemeral development infrastructure, where destroy is the convenient clean-up when the work is finished.[^tfdestroy] `terraform plan -destroy` shows what would be removed without removing it.[^tfdestroy] PropaneCloud is an example for a game environment: apply one root for the scoreboard, another for the vulnerable targets, and the same tool takes them down.[^cloud]

Three cautions for labs. First, state: Terraform keeps it by default in a local file named `terraform.tfstate`, with a backup beside it,[^tfstate] and a lab's state names every host you created, so keep it out of the repository and run `destroy` before deleting it, or you lose track of what is still running. Second, access keys: PropaneCloud's README warns to configure your SSH key and replace it in each `.tf` file where it applies;[^cloud] keep keys out of the files that get committed. Third, exposure, below.

## A linter for the usual mistakes

Labs ship with the same few exposures: a bridged network, a port published on every interface, an allow-from-anywhere network rule. A short check over the files before `up` or `apply` catches them. This sample works on text, so it needs none of the tools it checks.

<!-- check: run -->
```python
import re

CHECKS = [
    (re.compile(r'network\s+"public_network"'), "bridged network: reachable by the whole LAN"),
    (re.compile(r'cidr_blocks\s*=\s*\[?\s*"0\.0\.0\.0/0"'), "rule open to the whole internet"),
    (re.compile(r'^\s*-\s*"\d+:\d+"\s*$'), "port published on every host interface"),
]


def lint(name, text):
    findings = []
    for number, line in enumerate(text.splitlines(), 1):
        for pattern, message in CHECKS:
            if pattern.search(line):
                findings.append(f"{name}:{number}: {message}")
    return findings


vagrantfile = 'config.vm.network "public_network", ip: "192.168.1.100"\n'
terraform = '  cidr_blocks = ["0.0.0.0/0"]\n'
compose = 'ports:\n  - "80:80"\n  - "127.0.0.1:8080:80"\n'

for name, text in [("Vagrantfile", vagrantfile), ("lab.tf", terraform), ("compose.yml", compose)]:
    for finding in lint(name, text):
        print(finding)
```

<!-- check: output -->
```text
Vagrantfile:1: bridged network: reachable by the whole LAN
lab.tf:1: rule open to the whole internet
compose.yml:2: port published on every host interface
```

A finding is a prompt to decide, not always an error: a competition needs its targets reachable by players. The point is that the exposure is chosen rather than inherited from a template.

## Tear down on purpose

A lab that is not destroyed keeps costing money (cloud) or keeps being a vulnerable machine on a network (everywhere). Make teardown part of the plan: record what was created, who owns it, and when it is destroyed. Cloud resources, snapshots, downloaded boxes and images, and the state file are each separate things to remove.

## References

[^vagfile]: HashiCorp, *Vagrantfile*, Vagrant documentation. https://developer.hashicorp.com/vagrant/docs/vagrantfile (accessed 2026-12-12).
[^vagmulti]: HashiCorp, *Multi-Machine*, Vagrant documentation. https://developer.hashicorp.com/vagrant/docs/multi-machine (accessed 2026-12-12).
[^vagsnap]: HashiCorp, *vagrant snapshot*, Vagrant documentation. https://developer.hashicorp.com/vagrant/docs/cli/snapshot (accessed 2026-12-12).
[^vagdestroy]: HashiCorp, *vagrant destroy*, Vagrant documentation. https://developer.hashicorp.com/vagrant/docs/cli/destroy (accessed 2026-12-12).
[^spe]: InjectionSoftwareandSecurityLLC, *Sample-Propane-Environment*, README.md, Vagrantfile and snapshot scripts, GitHub. https://raw.githubusercontent.com/InjectionSoftwareandSecurityLLC/Sample-Propane-Environment/master/README.md (accessed 2026-12-12).
[^vd]: InjectionSoftwareandSecurityLLC, *vulndocker*, README.md, GitHub. https://raw.githubusercontent.com/InjectionSoftwareandSecurityLLC/vulndocker/main/README.md (accessed 2026-12-12).
[^dockerpub]: Docker, *Port publishing and mapping*, Docker Docs. https://docs.docker.com/engine/network/port-publishing/ (accessed 2026-12-12).
[^composenet]: Docker, *Networks*, Compose file reference. https://docs.docker.com/reference/compose-file/networks/ (accessed 2026-12-12).
[^tfdestroy]: HashiCorp, *terraform destroy command reference*, Terraform documentation. https://developer.hashicorp.com/terraform/cli/commands/destroy (accessed 2026-12-12).
[^tfstate]: HashiCorp, *State*, Terraform documentation, section Storing State. https://developer.hashicorp.com/terraform/language/state (accessed 2026-12-12).
[^cloud]: InjectionSoftwareandSecurityLLC, *PropaneCloud*, README.md, GitHub. https://raw.githubusercontent.com/InjectionSoftwareandSecurityLLC/PropaneCloud/main/README.md (accessed 2026-12-12).
