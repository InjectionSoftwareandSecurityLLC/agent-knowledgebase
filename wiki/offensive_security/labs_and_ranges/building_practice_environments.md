---
title: Building Practice Environments
summary: "Why red teamers build their own labs, what a good one needs (isolation, reproducibility, a way back to a clean state), the three shapes labs take, and the networking mistakes that turn a vulnerable lab into a real exposure."
sensitivity: public
skills:
  - ../../../skills/offensive_security/labs_and_ranges/build_vulnerable_lab/SKILL.md
external:
  - path: ../../../wiki/engineering/infrastructure/infrastructure_as_code.md
    by: author
    summary: >
      How declarative infrastructure code, state, plans and modules fit
      together in Terraform and OpenTofu; the engineering method that lab
      automation here reuses.
  - path: ../../../wiki/engineering/infrastructure/containers_and_images.md
    by: author
    summary: >
      How container images and runtimes work and how to run them safely;
      the base for the Docker-based lab targets described here.
last_verified: 2026-12-12
---

# Building Practice Environments

> **In short:** A lab is a place where attack techniques can be tried against systems you own, with nothing real at stake and a quick way back to a known-good state. The three things that make one worth having are isolation (the vulnerable machines cannot reach, or be reached from, anything real), reproducibility (the whole thing is described in files and rebuilt on demand) and cheap reset (snapshots or a rebuild).

Red teamers need somewhere to practise, to test a tool or payload before it goes near an engagement, and to rebuild a client-like environment without touching the client. NIST's guide to security testing lists "performing hands-on testing in a test environment" among the activities assessors should do regularly to keep their skills and tool kits current,[^nistskills] and notes that virtual machines let testers run several operating systems at once, which is useful for logging and documentation.[^nistvm] That is the whole case for a lab, and the rest of this page is how to build one without hurting yourself.

## Three shapes of lab

| Shape | What it is | Where it is covered |
|---|---|---|
| Vulnerable target | One or a few deliberately weak machines to practise a technique on | [Vulnerable targets and images](vulnerable_targets_and_images.md) |
| Competition range | Several targets plus a scoreboard, for a game between players | [CTF and KoTH platforms](ctf_and_koth_platforms.md) |
| Emulation range | A network built to resemble a particular environment, so an actor's behavior can be replayed and detected | [Adversary emulation ranges](adversary_emulation_ranges.md) |

The same plumbing runs under all three: a way to describe machines and networks in code, a place to run them, and a safe way to throw them away ([lab automation](lab_automation.md)). Running live malware in any of them adds its own rules ([safe malware handling](safe_malware_handling.md)).

## Isolation first

A vulnerable machine is, by design, something anyone who can reach it can take over. Where it can be reached from is therefore the main safety decision, and every layer of a typical lab has a setting for it.

**Virtual machines.** VirtualBox offers several network modes per adapter. Internal networking is "visible to selected virtual machines, but not to applications running on the host or to the outside world"; host-only networking creates a network containing the host and a set of VMs without using the host's physical interface; a bridged adapter puts the VM on the real network.[^vbox] Vagrant's VirtualBox provider makes private networks host-only by default,[^vagvbox] and Vagrant's own documentation says a private network "should never allow the general public access to your machine, public networks can."[^vagpub] It also warns that Vagrant boxes are "insecure by default and by design, featuring public passwords, insecure keypairs for SSH access, and potentially allow root access over SSH", so anyone on your network can reach one on a bridged adapter.[^vagpub] A bridged, public network is therefore a decision to expose a deliberately weak machine to every device on the LAN. Choose it only when players on other machines must reach the targets, as a competition does.

**Containers.** Docker's documentation says "Publishing container ports is insecure by default": a published port is available to the host and to the outside world, and including the loopback address in the publish flag limits it to the Docker host.[^dockerpub] For multi-container labs, Compose lets a network be marked `internal`, which creates "an externally isolated network".[^composenet]

<!-- check: skip: Compose excerpt; needs Docker to run -->
```yaml
services:
  victim:
    image: example/vulnerable-app:1.0
    ports:
      - "127.0.0.1:8080:80"   # reachable from this host only
    networks: [lab]
networks:
  lab:
    internal: true            # no route out of the lab network
```

**Cloud.** A cloud lab is real internet-facing infrastructure. Its network rules (security groups, firewall rules) are the isolation, so scope them to the addresses of the people who should play, never to the whole internet, and destroy the lab when the event ends ([lab automation](lab_automation.md)). Check the provider's own policy on running vulnerable or attack workloads before you build.

## Reproducible and resettable

Describe the lab in files, keep them in version control, and rebuild rather than repair. Vagrant's documentation says the Vagrantfile "is supposed to be committed to version control" so that anyone can check it out, run `vagrant up` and be on their way.[^vagfile] Snapshots record "a point-in-time state of a guest machine" so that you can "experiment and try things and quickly restore back to a previous state."[^vagsnap] A lab you cannot reset gets used once, because the first compromise changes it.

## Fidelity: how close to real

A lab only teaches what it models. A single vulnerable container teaches one technique; a lab with a domain, a few servers and workstations, and logging teaches how techniques chain together and what defenders see. Vagrant describes its multi-machine mode as useful for "[a]ccurately modeling a multi-server production topology, such as separating a web and database server", and notes that flattening a complex environment onto one machine is "an inaccurate model of the production setup".[^vagmulti] When the aim is to rehearse against a specific adversary, fidelity is set by the behavior you need to reproduce: see [adversary emulation ranges](adversary_emulation_ranges.md).

## The lab is also an authorization question

A lab is yours, so testing inside it needs no client permission, but three things still need it. Replicating a client's environment, or using their configuration, data or credentials to do so, belongs to the engagement's scope and rules of engagement, and client data does not go into a shared lab ([methodology: rules of engagement and scoping](../methodology/rules_of_engagement_and_scoping.md)). A competition lab run for others needs rules of its own, since players are authorized to attack the targets and nothing else. And a lab on cloud or shared infrastructure runs under that provider's terms. Anything that leaves the lab network is out of scope by definition.

## References

[^nistskills]: Karen Scarfone, Murugiah Souppaya, Amanda Cody and Angela Orebaugh, *Technical Guide to Information Security Testing and Assessment*, NIST SP 800-115, September 2008, section 6.4.1 Assessor Selection and Skills. https://nvlpubs.nist.gov/nistpubs/Legacy/SP/nistspecialpublication800-115.pdf (accessed 2026-12-12).
[^nistvm]: NIST SP 800-115, section 6.4.3 Technical Tools and Resources Selection (as above). The guide calls running VMs "Another more popular and functional option" than dual-booting. https://nvlpubs.nist.gov/nistpubs/Legacy/SP/nistspecialpublication800-115.pdf (accessed 2026-12-12).
[^vbox]: Oracle, *Oracle VM VirtualBox User Manual*, Virtual Networking. https://www.virtualbox.org/manual/topics/networkingdetails.html (accessed 2026-12-12).
[^vagvbox]: HashiCorp, *Networking - VirtualBox Provider*, Vagrant documentation. https://developer.hashicorp.com/vagrant/docs/providers/virtualbox/networking (accessed 2026-12-12).
[^vagpub]: HashiCorp, *Public Networks*, Vagrant documentation. https://developer.hashicorp.com/vagrant/docs/networking/public_network (accessed 2026-12-12).
[^dockerpub]: Docker, *Port publishing and mapping*, Docker Docs. https://docs.docker.com/engine/network/port-publishing/ (accessed 2026-12-12).
[^composenet]: Docker, *Networks*, Compose file reference, attribute `internal`. https://docs.docker.com/reference/compose-file/networks/ (accessed 2026-12-12).
[^vagfile]: HashiCorp, *Vagrantfile*, Vagrant documentation. https://developer.hashicorp.com/vagrant/docs/vagrantfile (accessed 2026-12-12).
[^vagsnap]: HashiCorp, *vagrant snapshot*, Vagrant documentation. https://developer.hashicorp.com/vagrant/docs/cli/snapshot (accessed 2026-12-12).
[^vagmulti]: HashiCorp, *Multi-Machine*, Vagrant documentation. https://developer.hashicorp.com/vagrant/docs/multi-machine (accessed 2026-12-12).
