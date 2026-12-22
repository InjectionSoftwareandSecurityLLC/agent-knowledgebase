---
name: deploy_service
description: >
  Deploy a long-running service to a Linux host with systemd or to Kubernetes:
  unprivileged user, restart policy, sandboxing, readiness checks, resource
  limits and a reversible rollout. Use when putting any service into
  production or reviewing a deployment.
sensitivity: public
wiki:
  - ../../../../wiki/engineering/infrastructure/linux_services_and_systemd.md
  - ../../../../wiki/engineering/infrastructure/kubernetes.md
  - ../../../../wiki/engineering/infrastructure/containers_and_images.md
  - ../../../../wiki/engineering/infrastructure/compose_and_local_stacks.md
  - ../../../../wiki/engineering/infrastructure/linux_users_permissions_and_filesystems.md
  - ../../../../wiki/engineering/infrastructure/reverse_proxies_and_tls_certificates.md
external: []
---

# Deploy a Service

**Use this when:** a service is going onto a Linux host (systemd) or a Kubernetes cluster. Public exposure is `expose_service_securely`; instrumentation is `add_observability`.

## Rules
- **Deploy a built, versioned artifact** (image tag or release file), never source built on the server.
- **Never run as root.** systemd: `DynamicUser=yes` or `User=`. Kubernetes: a non-root container user.
- **Config and secrets come from the environment or a secret store**, not baked into the artifact.
- **systemd unit:** `Type=exec` (or `notify` if the program reports readiness), `Restart=on-failure`, `RestartSec=`, `NoNewPrivileges=yes`, `ProtectSystem=strict`, `PrivateTmp=yes`, and `StateDirectory=` for writable data.
- **A restart loop is a bug,** not a state to leave running.
- **Kubernetes:** a Deployment with a specific image tag, a readiness probe, a startup probe if the start is slow, memory request and limit, CPU request, and a Service in front.
- **A liveness probe checks only the process itself,** never a dependency such as the database.
- **Every deploy has a one-command rollback** written down before the deploy: `kubectl rollout undo deployment/<name>`, or reinstall the previous release and restart the unit.
- **Data first:** a migration that the previous version cannot run against is two deploys, not one.
- **Listen on localhost or a private address;** a reverse proxy faces the internet.

## Steps
1. Build and tag the artifact; record the tag in the change.
2. **systemd:** write `/etc/systemd/system/<name>.service`; `systemctl daemon-reload`; `systemctl enable --now <name>`; `systemctl status <name>`; `journalctl -u <name> -n 50`.
3. Check the sandbox: `systemd-analyze security <name>` and add options the service tolerates, then retest.
4. **Kubernetes:** `kubectl apply -f deployment.yaml`; `kubectl rollout status deployment/<name>`; `kubectl get pods -l app=<name>`.
5. Verify from outside the service: health URL answers, one real request works, logs show no repeating errors.
6. Watch the error rate and latency until they settle (see `add_observability`); roll back at the first sustained regression.
7. Record what was deployed, when and by whom.

## Decisions
- If the host is a single small machine → systemd (optionally Compose) is enough; don't introduce Kubernetes for one service.
- If the service writes files → give it `StateDirectory=` (systemd) or a persistent volume (Kubernetes), and add the path to `backups`.
- If it must bind port 80 or 443 → put a reverse proxy in front, or grant only `CAP_NET_BIND_SERVICE`; not root.
- If the rollout stalls → `kubectl rollout undo` first, investigate after.
- If a cluster still runs the Ingress NGINX controller (retirement announced for March 2026) → plan the move to a maintained controller or Gateway implementation.
- If unsure → grill the maintainer.
