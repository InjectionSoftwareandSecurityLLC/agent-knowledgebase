---
title: Linux Users, Permissions and Filesystems
summary: How Linux decides who may touch a file, what the mode bits, umask, sticky bit and capabilities do, how to mount disks safely, and how to lock down SSH.
sensitivity: public
skills:
  - ../../../skills/engineering/infrastructure/configure_hosts/SKILL.md
  - ../../../skills/engineering/infrastructure/deploy_service/SKILL.md
external: []
last_verified: 2026-12-11
---

# Linux Users, Permissions and Filesystems

> **In short:** Every process runs as a user, and the kernel compares that user and its groups with the owner, group and mode bits on each file. Run services as dedicated unprivileged users, create files with a sensible umask, mount disks by UUID, and keep root and password logins off SSH. Privileges beyond that are granted in small pieces called capabilities, not by handing out root.

## Who a process is

A Linux process carries several identities. The effective user ID and effective group ID are what the kernel uses to determine the permissions the process has when accessing shared resources; the real IDs say who owns the process; and supplementary group IDs are an extra set used in permission checks for files and other shared resources.[^cred] Processes whose effective user ID is 0 are privileged and bypass kernel permission checks, while unprivileged processes are subject to full checking against their IDs.[^caps]

So "run as root" is not a small convenience. A bug in a root process can read and write everything. The remedy is a dedicated user per service; a service manager can allocate a throwaway one (see [Linux services and systemd](linux_services_and_systemd.md)).

## Mode bits

A file has an owner, a group and three permission triples: read, write and execute for the owner, the group and everyone else. `chmod` changes them using either symbolic modes such as `g+w` or an octal number.[^chmod] Three special bits matter for operations:

- **Set-user-ID** (`S_ISUID`) and set-group-ID make a program run with the file owner's or group's identity rather than the caller's. They are a privilege-escalation surface, so find unexpected ones with `find / -perm -4000` and remove what you cannot justify. (The `-perm` usage is a standard `find` idiom; it is not from the pages cited here.)
- **The sticky bit** on a directory means a file in it can be renamed or deleted only by the file's owner, by the directory's owner or by a privileged process.[^inode] That suits shared directories where many users create files.
- **Directory execute** permission is search permission: without it, a path lookup that must pass through the directory fails with a permission error.[^path]

For a directory that holds an application's data, a typical setup is owner the service user, group the people who maintain it, mode `750`, with nobody else getting access.

## umask

New files do not start with whatever mode you wish. A process's umask is a mask; the permissions in it are turned off from the mode requested by `open` or `mkdir`. If the parent directory has a default ACL, the umask is ignored and the inherited ACL is used instead.[^umask]

<!-- check: run -->
```python
import os
import stat
import tempfile

with tempfile.TemporaryDirectory() as d:
    for mask in (0o022, 0o077):
        os.umask(mask)
        path = os.path.join(d, f"file_{mask:03o}")
        with open(path, "w"):
            pass
        os.mkdir(path + "_dir")
        print(f"umask {mask:03o}: file {stat.S_IMODE(os.stat(path).st_mode):03o}, "
              f"dir {stat.S_IMODE(os.stat(path + '_dir').st_mode):03o}")
```

<!-- check: output -->
```text
umask 022: file 644, dir 755
umask 077: file 600, dir 700
```

A service that writes secrets or backups should set a restrictive umask itself rather than rely on whatever its parent had. Files created with the wrong mode and fixed later were readable in between.

## Capabilities: privilege in pieces

Since Linux 2.2, the privileges traditionally associated with the superuser are divided into distinct units called capabilities.[^caps] The classic use: `CAP_NET_BIND_SERVICE` lets a process bind to privileged port numbers, those below 1024, so a web server can listen on 443 without being root.[^caps] A service manager can grant just that one capability; see [Linux services and systemd](linux_services_and_systemd.md). The usual alternative is to listen on a high port behind a [reverse proxy](reverse_proxies_and_tls_certificates.md).

## Mounting disks

In `/etc/fstab`, `LABEL=` or `UUID=` can replace a device name, and the manual calls that the recommended method because device names depend on hardware detection order and can change when other disks are added or removed.[^fstab] Use `nofail` for a data disk that may be missing so the system still boots without it; it stops errors being reported for a device that does not exist.[^fstab]

```text
UUID=3e6be9de-8139-11d1-9106-a43f08d823a6  /srv/data  ext4  defaults,nofail  0  2
```

Two cautions that are judgements, not quotations. First, a service whose data disk failed to mount will happily write into the empty mount-point directory on the root disk, so make the service depend on the mount. Second, a filesystem is not a backup; see [backups and recovery](backups_and_recovery.md).

## SSH access

Remote login is the most attacked door on a host. In `sshd_config`, `PermitRootLogin` takes `yes`, `prohibit-password`, `forced-commands-only` or `no`, and its default is `prohibit-password`, which disables password and keyboard-interactive authentication for root.[^sshd] A sound baseline for a server:

```text
PermitRootLogin no
PasswordAuthentication no
```

Create a named administrator account with an SSH key and passwordless-or-not sudo as your policy dictates, test a second session before closing the first, and only then reload `sshd`. Firewalls and network placement are covered in [cloud networking and identity](cloud_networking_and_identity.md).

## What bites

- **`chmod 777` as a fix.** It silences the error and opens the file to everyone; find the real owner mismatch.
- **Different numeric IDs on different hosts or in containers.** A file owned by UID 1000 belongs to a different person elsewhere. Containers have the same issue with bind mounts; see [containers and images](containers_and_images.md).
- **Secrets readable by group or others** because the umask was permissive.
- **Locking yourself out** by changing SSH settings without a spare session.

**Defending it in operation:** [Linux Host Hardening](../../defensive_security/hardening/linux_host_hardening.md) (Defensive Security).

## References

[^cred]: Linux man-pages project, *credentials(7)*. https://manpages.debian.org/bookworm/manpages/credentials.7.en.html (accessed 2026-12-11).
[^caps]: Linux man-pages project, *capabilities(7)*. https://manpages.debian.org/testing/manpages/capabilities.7.en.html (accessed 2026-12-11).
[^chmod]: GNU Coreutils, *chmod(1)*. https://manpages.debian.org/testing/coreutils/chmod.1.en.html (accessed 2026-12-11).
[^inode]: Linux man-pages project, *inode(7)*. https://manpages.debian.org/bookworm/manpages/inode.7.en.html (accessed 2026-12-11).
[^path]: Linux man-pages project, *path_resolution(7)*. https://manpages.debian.org/testing/manpages/path_resolution.7.en.html (accessed 2026-12-11).
[^umask]: Linux man-pages project, *umask(2)*. https://manpages.debian.org/testing/manpages-dev/umask.2.en.html (accessed 2026-12-11).
[^fstab]: util-linux project, *fstab(5)*. https://manpages.debian.org/testing/mount/fstab.5.en.html (accessed 2026-12-11).
[^sshd]: OpenSSH project, *sshd_config(5)*. https://manpages.debian.org/testing/openssh-server/sshd_config.5.en.html (accessed 2026-12-11).
