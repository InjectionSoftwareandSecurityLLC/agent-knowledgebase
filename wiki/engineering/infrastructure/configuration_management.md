---
title: Configuration Management and Machine Images
summary: Where Ansible, Salt, cloud-init, Packer and Vagrant each fit, what idempotency means in practice, and how to choose between configuring a host and baking an image.
sensitivity: public
skills:
  - ../../../skills/engineering/infrastructure/configure_hosts/SKILL.md
external: []
last_verified: 2026-12-11
---

# Configuration Management and Machine Images

> **In short:** There are two ways to get a host into a known state: configure it after it exists (Ansible, Salt, cloud-init), or build the finished image first and boot copies of it (Packer). Vagrant gives developers the same thing locally as a disposable virtual machine. Whichever you use, the discipline is the same: write the desired state down, make running it twice harmless, and keep secrets out of the files.

These tools overlap, and teams mix them. A common arrangement is Packer building a base image, cloud-init setting per-instance details at first boot, and Ansible or Salt handling anything that changes over the life of the machine. The table is a map, not a ranking.

| Tool | Does | Runs |
|---|---|---|
| Ansible | Applies playbooks of tasks to hosts | From a control machine, over SSH[^ansible] |
| Salt | Applies states and runs remote commands | A master with minions, or agentless with `salt-ssh`[^salt] |
| cloud-init | Sets up a new cloud instance at boot | On the instance, during first boot[^cloudinit] |
| Packer | Builds identical machine images | On a build machine, before any instance exists[^packer] |
| Vagrant | Manages the lifecycle of local virtual machines | On a developer's computer[^vagrant] |

## Ansible and idempotency

Ansible playbooks are written in YAML, and Ansible reaches machines over SSH with existing OS credentials.[^ansible] A playbook is a list of tasks, and the key property to aim for is idempotency: most modules check whether the desired final state is already achieved and do nothing if so, so running a playbook once or many times gives the same outcome. The documentation is plain that not all modules and playbooks behave that way, and advises testing in a sandbox if you are unsure.[^playbooks]

```yaml
- name: Web servers
  hosts: web
  become: true
  tasks:
    - name: Install nginx
      ansible.builtin.package:
        name: nginx
        state: present

    - name: Ensure nginx is running and enabled
      ansible.builtin.service:
        name: nginx
        state: started
        enabled: true
```

Those two tasks describe a state ("present", "started"), so a second run changes nothing. A task that calls the `command` or `shell` module with a raw command has no such check unless you add one. That follows from how the state-describing modules work and is a judgement, not a documented rule.

Check mode runs a playbook without applying any alterations, which is the way to test before production.[^playbooks] Ansible Vault encrypts sensitive data such as passwords, so the encrypted content can be placed under source control and shared more safely.[^vault]

## Salt

A basic Salt installation is a master managing one or more minions. A minion can run the `salt-minion` service, or be agentless through `salt-ssh` or `salt-proxy`, and a minion running the service can run commands without a master in standalone mode.[^salt] The master-and-minion model means another service to secure and keep running; for a team that already uses Ansible, a second tool needs a reason (a judgement).

## cloud-init

cloud-init runs when a cloud instance is created. It sets the hostname, configures network interfaces, creates user accounts and runs scripts, so every instance is configured the same way.[^cloudinit] It works in two phases: an early boot stage before networking, which identifies the datasource, fetches metadata plus vendor-data and user-data, and writes the network configuration; then a late stage, which applies the rest of the user-data and can hand off to tools like Ansible, Puppet or Chef.[^cloudinit]

User-data in cloud-config form starts with `#cloud-config`:

```yaml
#cloud-config
package_update: true
packages:
  - nginx
ssh_pwauth: false
users:
  - name: deploy
    sudo: ALL=(ALL) NOPASSWD:ALL
    shell: /bin/bash
    lock_passwd: true
    ssh_authorized_keys:
      - ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAIEXAMPLEEXAMPLEEXAMPLEEXAMPLEEXAMPLEEXAMPLEEXAMPLE deploy@example
```

The module that handles `ssh_pwauth` controls whether sshd accepts password logins, and `ssh_authorized_keys` under a user installs that user's public keys.[^cimodules] Passwordless sudo on a deploy user is a convenience with a cost; scope it to what the account needs. User-data is configuration that travels with the instance definition, so a long-lived secret does not belong in it; that is a judgement, and the better pattern is to fetch secrets at run time from a secret store.

## Packer and images

Packer creates identical machine images for multiple platforms from a single source configuration. It does not replace configuration management; when building images it can use tools like Chef or Puppet to install software onto the image.[^packer] The trade-off against configuring a host after boot:

- **Baked image:** fast, repeatable boots and fewer moving parts at start-up; but a change means a new image and a rollout, and images need a patching schedule.
- **Configure at boot or afterwards:** quick to change and fine for long-lived hosts; but a host's state is the result of everything that has run on it, so drift is possible and boot takes longer.

Both are judgements, not measured claims. Many teams bake the slow, stable parts and configure the fast-changing parts later.

## Vagrant

Vagrant is the command line tool for managing the lifecycle of virtual machines, and gives a developer a disposable, consistent environment described by a `Vagrantfile`: with that file, you just run `vagrant up` and everything is in place.[^vagrantintro] It is for development and test labs, not for production hosts. Pair it with the same Ansible playbooks you use elsewhere, so the lab and the real machines are built by the same code.

## What bites

- **Hand edits on a managed host.** The next run reverts them or, worse, does not and the host drifts.
- **Non-idempotent tasks** that append a line every run.
- **Secrets in plain YAML** committed to version control.
- **`latest` everywhere.** Pin package and base image versions, so a rebuild is not a surprise; see [containers and images](containers_and_images.md).
- **Treating a lab VM as a template for production.** Lab convenience (default credentials, wide-open network rules) must not travel.

For the host itself, see [Linux services and systemd](linux_services_and_systemd.md) and [Linux users, permissions and filesystems](linux_users_permissions_and_filesystems.md). Declaring the cloud resources the hosts run on is [infrastructure as code](infrastructure_as_code.md).

## References

[^ansible]: Ansible project, *Introduction to Ansible*, Ansible Community Documentation. https://docs.ansible.com/projects/ansible/latest/getting_started/introduction.html (accessed 2026-12-11).
[^playbooks]: Ansible project, *Ansible playbooks*, Ansible Community Documentation. https://docs.ansible.com/projects/ansible/latest/playbook_guide/playbooks_intro.html (accessed 2026-12-11).
[^vault]: Ansible project, *Protecting sensitive data with Ansible vault*, Ansible Community Documentation. https://docs.ansible.com/projects/ansible/latest/vault_guide/vault.html (accessed 2026-12-11).
[^salt]: Salt Project, *Salt overview*, Salt user guide. https://docs.saltproject.io/salt/user-guide/en/latest/topics/overview.html (accessed 2026-12-11).
[^cloudinit]: cloud-init project, *Introduction to cloud-init*. https://cloudinit.readthedocs.io/en/latest/explanation/introduction.html (accessed 2026-12-11).
[^cimodules]: cloud-init project, *Module reference*. https://cloudinit.readthedocs.io/en/latest/reference/modules.html (accessed 2026-12-11).
[^packer]: HashiCorp, *Introduction*, Packer documentation. https://developer.hashicorp.com/packer/docs/intro (accessed 2026-12-11).
[^vagrant]: HashiCorp, *Documentation*, Vagrant. https://developer.hashicorp.com/vagrant/docs (accessed 2026-12-11).
[^vagrantintro]: HashiCorp, *Introduction*, Vagrant documentation. https://developer.hashicorp.com/vagrant/intro (accessed 2026-12-11).
