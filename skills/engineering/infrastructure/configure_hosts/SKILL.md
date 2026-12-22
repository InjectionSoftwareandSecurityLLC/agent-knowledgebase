---
name: configure_hosts
description: >
  Configure Linux hosts repeatably: Ansible playbooks, cloud-init user data,
  Packer images and Vagrant labs, plus the baseline of users, SSH and mounts.
  Use when setting up servers, lab machines or images, or when a host has
  drifted from what the code says.
sensitivity: public
wiki:
  - ../../../../wiki/engineering/infrastructure/configuration_management.md
  - ../../../../wiki/engineering/infrastructure/linux_services_and_systemd.md
  - ../../../../wiki/engineering/infrastructure/linux_users_permissions_and_filesystems.md
external: []
---

# Configure Hosts

**Use this when:** a Linux machine, image or lab VM needs to be set up in a way someone can repeat. Scope: Ansible first; Salt only if the project already uses it.

## Rules
- **Everything is code in version control:** playbooks, user data, Packer templates, `Vagrantfile`. No hand edits on a managed host; if one is needed in an emergency, put it into the code afterwards.
- **Idempotent tasks:** use state-describing modules (`package`, `service`, `file`, `user`, `template`) rather than `command` or `shell`. If `command` is unavoidable, add `creates:` or `changed_when:`.
- **Check mode first:** `ansible-playbook site.yml --check --diff` before a real run on production.
- **Secrets:** Ansible Vault (`ansible-vault encrypt_string`) or a secret store; never plain YAML in the repository, never in cloud-init user data.
- **Pin versions** of packages, base images and boxes where a rebuild must be repeatable.
- **Baseline for every server:** a named admin account with SSH keys, `PermitRootLogin no`, `PasswordAuthentication no`, automatic security updates, time sync, a firewall allowing only what the host serves.
- **Unprivileged service users;** data under `/srv/<name>` or the unit's `StateDirectory=`, mode `750`, owner the service user.
- **Disks mounted by `UUID=`** in `/etc/fstab`, with `nofail` on data disks that may be absent.
- **Lab convenience stays in the lab:** default credentials, open firewalls and shared keys never go into a production template.
- **Images are rebuilt on a schedule,** not patched by hand.

## Steps
1. Write an inventory (`inventory.ini` or YAML) with groups per role; test connectivity: `ansible all -m ping`.
2. Write one playbook per role; keep tasks small and named.
3. Dry-run: `ansible-playbook site.yml --check --diff`.
4. Run it, then run it again; the second run must report `changed=0`.
5. For cloud instances: keep user data to the minimum (create the admin user, install the agent or pull the playbook); do the rest from Ansible. Start the file with `#cloud-config`.
6. For images: `packer init`, `packer validate`, `packer build`; use the same playbook as the provisioner so image and live hosts match.
7. For local labs: `vagrant up`, provision with the same playbook, `vagrant destroy -f` when done.
8. Lock down SSH last, from a second open session: edit `sshd_config`, `sshd -t`, reload, test a new login before closing the old one.

## Decisions
- If a host is long-lived and changes often → configure at boot and re-run Ansible on a schedule.
- If hosts are replaced rather than repaired, or boot time matters → bake an image with Packer and keep first-boot config minimal.
- If a task is not idempotent and can't be made so → isolate it, guard it with a condition, and say so in a comment.
- If a lab and production share a playbook → a variable file per environment, and production values never default to lab values.
- If the host faces the internet or holds customer data → also [harden_linux_host](../../../defensive_security/hardening/harden_linux_host/SKILL.md).
- If unsure → grill the maintainer.
