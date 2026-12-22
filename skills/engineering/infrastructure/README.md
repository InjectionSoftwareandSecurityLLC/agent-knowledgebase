---
sensitivity: public
---

# Infrastructure

Packaging, running, exposing, observing and recovering software. Unless a skill says otherwise, these assume Linux hosts, Docker, and either systemd or Kubernetes; Terraform or OpenTofu for cloud resources.

| Skill | Use when |
|---|---|
| [containerize_app](containerize_app/SKILL.md) | Writing or reviewing a Dockerfile and Compose stack |
| [terraform_project](terraform_project/SKILL.md) | Creating or changing infrastructure with Terraform or OpenTofu |
| [deploy_service](deploy_service/SKILL.md) | Putting a service into production on systemd or Kubernetes |
| [configure_hosts](configure_hosts/SKILL.md) | Setting up servers, images or lab VMs repeatably with Ansible, cloud-init, Packer or Vagrant |
| [expose_service_securely](expose_service_securely/SKILL.md) | Publishing a service: DNS, reverse proxy, TLS, firewall |
| [add_observability](add_observability/SKILL.md) | Adding logs, metrics, traces, SLOs and burn-rate alerts |
| [run_incident](run_incident/SKILL.md) | Handling a production incident and writing the postmortem |
| [backups](backups/SKILL.md) | Setting up and testing backups and restores |

The matching articles are in [wiki/engineering/infrastructure](../../../wiki/engineering/infrastructure/README.md).
