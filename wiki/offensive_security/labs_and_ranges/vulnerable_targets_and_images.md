---
title: Vulnerable Targets and Images
summary: "The deliberately weak machines a lab is built from, how they are packaged (container images, Vagrant boxes), and the Injection org's own sets: the vulndocker images, the Sample-Propane-Environment boxes and VagrantSec's attacker and analyst workstations."
sensitivity: public
skills:
  - ../../../skills/offensive_security/labs_and_ranges/build_vulnerable_lab/SKILL.md
  - ../../../skills/offensive_security/labs_and_ranges/stand_up_koth/SKILL.md
external:
  - path: ../../../wiki/engineering/infrastructure/containers_and_images.md
    by: author
    summary: >
      How container images and runtimes work and how to run them safely;
      the base for the container targets described here.
  - path: ../../../wiki/engineering/infrastructure/compose_and_local_stacks.md
    by: author
    summary: >
      Defining multi-container stacks in Compose files and running them
      locally; the format the vulndocker targets use.
last_verified: 2026-12-12
---

# Vulnerable Targets and Images

> **In short:** A vulnerable target is a machine whose weakness is known and intended, packaged so it can be started in one command and thrown away. The two packagings are containers (one folder per vulnerable app or CVE, started with Compose) and Vagrant boxes (full virtual machines, including Windows). The public sets are the Injection org's vulndocker images, the boxes in Sample-Propane-Environment, and the attacker and analyst workstations in VagrantSec.

Practising a technique needs a target that has the flaw, at the version that has it, with nothing else going on. Containers and VM boxes make that a repeatable download instead of a weekend of installing old software. How such a target is run safely is covered in [building practice environments](building_practice_environments.md); the construction procedure is the [build_vulnerable_lab](../../../skills/offensive_security/labs_and_ranges/build_vulnerable_lab/SKILL.md) skill.

## Container targets: vulndocker

`vulndocker` is the Injection org's collection of vulnerable Docker images, described in its repository as "A bunch of vulnerable docker images for CTF stuff".[^vdrepo] Its README is blunt about the risk ("WARNING THESE IMAGES ARE VULNERABLE YOU WILL GET PWNED") and says the machines come directly from the open Vulhub project: the repository's authors "just modified and organized them here for game purposes".[^vdreadme] The layout is one folder per vulnerable application or CVE, each with a `docker-compose.yml`; the repository holds folders for Drupal, mongo-express, Ruby, SaltStack, Samba, Shellshock, Tomcat and a Log4j image, plus a copy of the intentionally vulnerable RailsGoat application.[^vdtree]

A target's whole definition can be this small:[^vdlog]

<!-- check: run -->
```yaml
version: '2'
services:
 log4j:
   image: vulhub/log4j:2.8.1
   ports:
    - "4712:4712"
```

The image tag is the vulnerability: the vulnerable library version is pinned, so the lab does not drift to a patched release. The repository's README says each system "exposes port 80 by default for Propane KoTH compatibility", so that the scoring server in a [King-of-the-Hill game](ctf_and_koth_platforms.md) can check every box the same way.[^vdreadme] Not every compose file follows that (the one above publishes only its own service port), so check a target's ports before wiring it into a scoreboard. These compose files publish ports without naming a host address, which Docker documents as reachable from outside the host,[^dockerpub] so run them on an isolated network unless the game needs otherwise.

Starting and stopping is the point of the format: the README says to go into a folder and bring it up with Compose, and to bring it down from the same folder.[^vdreadme]

## VM targets: boxes

Some targets cannot be containers: Windows machines, old Linux distributions with their own init system, appliances. Those are packaged as Vagrant boxes. The Injection org's Sample-Propane-Environment is a Vagrantfile defining eight machines: a scoreboard VM, DVWA, two custom challenge boxes, two Metasploitable 3 images (Windows 2008 and Ubuntu 14.04, published by Rapid7), a "webmaster" box and a custom "moo" box.[^spe] Vagrant defines several machines in one Vagrantfile with `config.vm.define`,[^vagmulti] and the sample is a worked example. Its README carries a warning to reuse: the images "SHOULD NOT BE DEPLOYED IN AN ENVIRONMENT THAT IS NOT INTENDED TO BE EXPLOITED/HACKED".[^spe]

The same repository shows the habits that make VM labs usable: scripts that snapshot every machine after the first boot, restore them all (or all but the scoreboard) to that pristine state, and delete the snapshots.[^spe] Its README also lists its own known issues (a manual log-file step, placeholder addresses that need correcting, a flaky legacy box), a useful reminder that a published lab needs maintenance like any other software.[^spe] The sample's Vagrantfile attaches every machine to a bridged `public_network`, most with fixed addresses on one subnet, which suits a LAN party where players must reach the boxes, and which Vagrant's documentation warns exposes insecure boxes to everyone on that network.[^vagpub] For solo practice, use a private network instead.

## Attacker and analyst workstations: VagrantSec

A lab also needs the machine you attack from and the machine you analyse on. `3ndG4me`'s [VagrantSec](https://github.com/3ndG4me/VagrantSec) is described as "Security VM set up scripts/Vagrantfiles for Penetration Testing and Malware Analysis (Kali Linux and FlareVM)".[^vsec] The Kali Vagrantfile uses the `kalilinux/rolling` box; its README says to configure the Vagrantfile before `vagrant up` if other keys are wanted, and: "ALWAYS change the root password and disallow password auth in favor of ssh keys for extra protection once it is set up".[^vsecKali] That caution is the same one Vagrant gives for any stock box: the default credentials are public. The FlareVM Vagrantfile names a custom `3ndG4me/FlareVM` box for a Windows analysis workstation;[^vsecFlare] see [safe malware handling](safe_malware_handling.md) for how to use one.

## Choosing and vetting a target

- **Pin the version** that has the flaw; an unpinned image tag gives you the patched software next month.
- **Record where it came from.** vulndocker credits Vulhub; a target you did not build is code you did not review, so read its Dockerfile or compose file before running it (the same care you would give any code you did not write).
- **Read the target's own README** for the intended entry points and default credentials, then change nothing about them: a lab is more useful when its answers are known.
- **Prefer a snapshot or a rebuild** to repairing a target after a session.
- **Keep it off the internet.** See [building practice environments](building_practice_environments.md).

## References

[^vdrepo]: InjectionSoftwareandSecurityLLC, *vulndocker*, GitHub repository description and file tree. https://github.com/InjectionSoftwareandSecurityLLC/vulndocker (accessed 2026-12-12).
[^vdreadme]: InjectionSoftwareandSecurityLLC, *vulndocker*, README.md. https://raw.githubusercontent.com/InjectionSoftwareandSecurityLLC/vulndocker/main/README.md (accessed 2026-12-12).
[^vdtree]: InjectionSoftwareandSecurityLLC, *vulndocker*, repository file tree (folders `drupal`, `mongo-express`, `ruby`, `saltstack`, `samba`, `shellshock`, `tomcat`, `railsgoat` and `CVE-2017-5645`). https://github.com/InjectionSoftwareandSecurityLLC/vulndocker (accessed 2026-12-12).
[^vdlog]: InjectionSoftwareandSecurityLLC, *vulndocker*, `CVE-2017-5645/docker-compose.yml`. https://raw.githubusercontent.com/InjectionSoftwareandSecurityLLC/vulndocker/main/CVE-2017-5645/docker-compose.yml (accessed 2026-12-12).
[^spe]: InjectionSoftwareandSecurityLLC, *Sample-Propane-Environment*, README.md and Vagrantfile. https://raw.githubusercontent.com/InjectionSoftwareandSecurityLLC/Sample-Propane-Environment/master/README.md (accessed 2026-12-12).
[^vagmulti]: HashiCorp, *Multi-Machine*, Vagrant documentation. https://developer.hashicorp.com/vagrant/docs/multi-machine (accessed 2026-12-12).
[^vagpub]: HashiCorp, *Public Networks*, Vagrant documentation. https://developer.hashicorp.com/vagrant/docs/networking/public_network (accessed 2026-12-12).
[^dockerpub]: Docker, *Port publishing and mapping*, Docker Docs. https://docs.docker.com/engine/network/port-publishing/ (accessed 2026-12-12).
[^vsec]: 3ndG4me, *VagrantSec*, README.md, GitHub. https://raw.githubusercontent.com/3ndG4me/VagrantSec/master/README.md (accessed 2026-12-12).
[^vsecKali]: 3ndG4me, *VagrantSec*, Linux/Kali/README.md and VagrantFile, GitHub. https://raw.githubusercontent.com/3ndG4me/VagrantSec/master/Linux/Kali/README.md (accessed 2026-12-12).
[^vsecFlare]: 3ndG4me, *VagrantSec*, Windows/FlareVM/Vagrantfile, GitHub. https://raw.githubusercontent.com/3ndG4me/VagrantSec/master/Windows/FlareVM/Vagrantfile (accessed 2026-12-12).
