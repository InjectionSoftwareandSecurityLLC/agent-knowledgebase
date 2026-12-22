---
sensitivity: public
---

# Infrastructure

How software is packaged, run, exposed, observed and recovered: containers, orchestration, infrastructure as code, hosts, networking, and operating a service. The matching how-to skills are in [skills/engineering/infrastructure](../../../skills/engineering/infrastructure/README.md).

| Article | What it explains |
|---|---|
| [Containers and Images](containers_and_images.md) | What a container is, image layers, and Dockerfile habits for fast, small, repeatable builds |
| [Compose and Local Stacks](compose_and_local_stacks.md) | Multi-container stacks, start-up order versus readiness, volumes, profiles and variables |
| [Kubernetes](kubernetes.md) | Pods, Deployments, Services, probes, resources, Secrets and getting traffic in |
| [Infrastructure as Code with Terraform and OpenTofu](infrastructure_as_code.md) | Plans, state, modules, locking and refactoring, and where the two tools differ |
| [Configuration Management and Machine Images](configuration_management.md) | Ansible, Salt, cloud-init, Packer and Vagrant, and configuring a host versus baking an image |
| [Linux Services and systemd](linux_services_and_systemd.md) | Unit files, start-up types, restarts, sandboxing, timers and the journal |
| [Linux Users, Permissions and Filesystems](linux_users_permissions_and_filesystems.md) | Process identity, mode bits, umask, capabilities, mounts and SSH access |
| [DNS](dns.md) | Resolvers, records, the CNAME rule, TTLs and negative caching |
| [Reverse Proxies and TLS Certificates](reverse_proxies_and_tls_certificates.md) | Proxies, forwarded headers, ACME, shorter certificate lifetimes, TLS versions and HSTS |
| [Cloud Networking and Identity](cloud_networking_and_identity.md) | Subnets, security groups, roles and temporary credentials, the metadata service |
| [Observability](observability.md) | Logs, metrics, traces, W3C trace context, OpenTelemetry and the Collector |
| [Reliability and SLOs](reliability_and_slos.md) | SLIs, SLOs, error budgets and burn-rate alerts |
| [Incident Response](incident_response.md) | Incident roles, mitigation first, communication, and blameless postmortems |
| [Backups and Recovery](backups_and_recovery.md) | Recovery targets, 3-2-1, consistent database copies, encryption and restore drills |
