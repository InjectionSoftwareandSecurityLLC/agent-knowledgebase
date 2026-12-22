---
name: harden_containers
description: >
  Run Docker containers with least privilege: non-root user, dropped
  capabilities, read-only filesystem, protected daemon socket, loopback port
  binds, default seccomp, scanned images and rootless mode. Use when writing
  or reviewing a Dockerfile, compose file or container host.
sensitivity: public
wiki:
  - ../../../../wiki/defensive_security/hardening/container_hardening.md
external:
  - path: ../../../engineering/infrastructure/containerize_app/SKILL.md
    by: author
    summary: >
      How to build and run an app in a container. This skill adds the
      runtime security settings on top of it.
---

# Harden Containers

**Use this when:** writing a Dockerfile or compose file, deploying a container, or auditing a Docker host.
## Rules
- Non-root: a `USER` in the image, or `user:` in compose.
- `cap_drop: [ALL]`, add back only what is needed. Never `privileged: true`.
- `security_opt: [no-new-privileges:true]`; keep Docker's default seccomp profile.
- `read_only: true` with a `tmpfs` for scratch; mount volumes `:ro` when only read.
- Never mount `/var/run/docker.sock`; never expose the daemon on TCP without TLS.
- Publish ports to `127.0.0.1` unless public; databases and model servers get no `ports:` at all.
- Set memory and process limits; pin images by version (digest where possible).
- Scan images in CI and rebuild on a cadence.

## Tools

| Need | Default | Alternatives | Notes |
|---|---|---|---|
| Image & config scanning | Trivy | Grype for CVE-only image scans; Kubescape for Kubernetes manifests | Apache-2.0; free, local/CI; pulls vulnerability DB locally |
| Dockerfile linting | Hadolint | `trivy config` for unified misconfiguration checks | GPL-3.0; free, runs locally or in CI |
| Host daemon & runtime audit | `docker-bench-security` | Rootless Docker or Podman when daemonless/rootless isolation fits | Apache-2.0; free; checks CIS Docker v1.6.0 (behind CIS v1.9.1); needs host PID/network access |

## Steps
1. Start from a pinned minimal base ([containerize_app](../../../engineering/infrastructure/containerize_app/SKILL.md)).
2. Apply the compose example in the paired article.
3. Remove every `docker.sock` mount; if a tool insists, replace the tool.
4. Put app and database on a user-defined network; publish only the proxy.
5. Add an image scan to CI ([pipeline_security_gates](../../devsecops/pipeline_security_gates/SKILL.md)).
6. On the host: update Docker and the kernel; consider rootless mode; run Docker Bench for Security and compare to the CIS Docker Benchmark.
7. Verify from outside ([audit_exposure](../../network_defense/audit_exposure/SKILL.md)).

## Decisions
- If a container needs a capability → add that one (`cap_add`), note why.
- If untrusted code runs (agents, user plugins) → separate host or VM-level isolation; a container shares the kernel.
- If you move to Kubernetes → enforce the Pod Security Standards Baseline, then Restricted.
- If rootless breaks a feature → try `userns-remap`; record the exception.
- If unsure → grill the maintainer.
