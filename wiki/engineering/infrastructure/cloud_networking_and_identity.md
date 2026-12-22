---
title: Cloud Networking and Identity
summary: The network layout (subnets, gateways, firewalls) and the identity model (roles and temporary credentials) that decide what in a cloud account can reach what, using AWS as the worked example.
sensitivity: public
skills:
  - ../../../skills/engineering/infrastructure/expose_service_securely/SKILL.md
  - ../../../skills/engineering/infrastructure/terraform_project/SKILL.md
external: []
last_verified: 2026-12-11
---

# Cloud Networking and Identity

> **In short:** Two questions decide most cloud security: which network paths exist to a resource, and who or what may call which API. Keep workloads in private subnets behind a firewall that allows only the traffic you name, and give every person and program a role with temporary credentials and the least permission that works.

The names differ between providers, but the model is the same everywhere: a private network you carve into subnets, stateful firewalls attached to resources, and an identity system that issues short-lived credentials. This page uses Amazon Web Services for concrete terms and cites its documentation; check your provider's names for the same ideas.

## Network layout

An Amazon VPC is a virtual network, divided into subnets. A subnet is public when its route table sends internet-bound traffic to an internet gateway.[^vpc] A default VPC includes an internet gateway, and each default subnet is public.[^vpc] An instance in a private subnet can still reach the internet through a NAT device: NAT maps multiple private IPv4 addresses to one public address, so outbound connections work but unsolicited inbound connections from the internet are prevented.[^vpc]

A reasonable default layout, which is a judgement and not a documented rule: load balancers and proxies in public subnets; application servers and databases in private subnets; databases reachable only from the application tier.

## Security groups

A security group acts as a virtual firewall for the resources it is attached to: the only traffic that reaches the instance is traffic the group's rules allow. Each inbound rule specifies a source, a port range and a protocol.[^sg] If no rule allows SSH, you cannot connect with SSH.[^sg] Security groups are stateful: response traffic for an allowed request is allowed regardless of the opposite direction's rules.[^sg] They do not filter traffic to and from some AWS services, including DNS, DHCP and the EC2 instance metadata service.[^sg] That last item matters, as below.

The commonest bad rule is opening a management port to everyone. State the allowed source explicitly:

```hcl
variable "admin_cidr" {
  description = "Address range allowed to reach SSH. No default on purpose."
  type        = string
}

resource "aws_security_group" "app" {
  name_prefix = "app-"
  vpc_id      = var.vpc_id

  ingress {
    description     = "HTTPS from the load balancer only"
    from_port       = 443
    to_port         = 443
    protocol        = "tcp"
    security_groups = [aws_security_group.lb.id]
  }

  ingress {
    description = "SSH from the admin range"
    from_port   = 22
    to_port     = 22
    protocol    = "tcp"
    cidr_blocks = [var.admin_cidr]
  }
}
```

The `admin_cidr` variable has no default, so a plan cannot be applied without choosing a value; a default of `0.0.0.0/0` would silently publish the port. Better still is to have no inbound SSH at all and use a session service your provider offers, so access is through identity rather than a network path. See [Linux users, permissions and filesystems](linux_users_permissions_and_filesystems.md) for hardening the daemon itself.

## Identity: roles and temporary credentials

AWS's security guidance has a clear order of preference:

- **People** should use federation with an identity provider and get temporary credentials by assuming roles; AWS recommends IAM Identity Center for central access management.[^iam]
- **Workloads** should use IAM roles. On compute services such as EC2 or Lambda, AWS delivers the temporary credentials of a role to the resource, and applications built with an AWS SDK find and use them, so there is no need to distribute long-lived credentials for an IAM user.[^iam]
- **Workloads outside the cloud**, including CI/CD platforms, can still use temporary credentials, but you must deliver them; one route is IAM Roles Anywhere with an X.509 certificate.[^iam]

For CI there is a more direct route. GitHub's OpenID Connect support lets a workflow exchange a short-lived token for cloud credentials, so you do not copy cloud credentials into long-lived repository secrets; you configure the trust on the cloud provider and request a short-lived access token in the workflow.[^oidc] The trust policy should name the repository and branch that may assume the role, otherwise any workflow can. That scoping advice is a judgement, and the provider docs list the claim names to match.

Least privilege means granting only what a task needs. The IAM guidance lists steps toward it: start from managed policies, use Access Analyzer to generate policies from observed activity, and regularly remove unused users, roles, permissions and credentials.[^iam] Wildcards (`"Action": "*"`, `"Resource": "*"`) in a role you wrote yourself are a smell.

## The metadata service

An instance can ask a local metadata endpoint for information, including the temporary credentials of its role. Version 2 (IMDSv2) is session-oriented: a request first creates a session token and then uses it for later requests; version 1 is plain request and response.[^imds] The metadata endpoint is outside the reach of security-group filtering.[^sg] As a judgement, an application which can be tricked into fetching arbitrary URLs (server-side request forgery) could then reach it, which is why AWS's documentation points readers to its guidance on defense in depth against open firewalls, reverse proxies and SSRF vulnerabilities.[^imds] Requiring the session-oriented IMDSv2 only is a cheap step in that direction. Set the requirement in your infrastructure code (see [infrastructure as code](infrastructure_as_code.md)) so it holds for every instance.

## What bites

- **`0.0.0.0/0` on a management port or a database.**
- **Long-lived access keys** in a repository, a CI secret or an environment file. Replace with roles and federation.
- **One shared role for everything**, so a compromise of the smallest service gives access to all data.
- **Public by accident.** Check storage buckets and database settings, not only security groups.
- **Treating the firewall as the only control.** A reachable service still needs authentication; see [reverse proxies and TLS](reverse_proxies_and_tls_certificates.md) for the front door.
- **Click-built networks.** Changes made in the console are invisible to review; declare them as code.

**Defending it in operation:** [Workload Identity and Least-Privilege Cloud Access](../../defensive_security/identity_and_access/workload_identity.md), [Cloud Account Baseline](../../defensive_security/hardening/cloud_account_baseline.md), [Network Segmentation](../../defensive_security/network_defense/network_segmentation.md) (Defensive Security).

## References

[^vpc]: Amazon Web Services, *How Amazon VPC works*, Amazon VPC User Guide. https://docs.aws.amazon.com/vpc/latest/userguide/how-it-works.html (accessed 2026-12-11).
[^sg]: Amazon Web Services, *Control traffic to your AWS resources using security groups*, Amazon VPC User Guide. https://docs.aws.amazon.com/vpc/latest/userguide/vpc-security-groups.html (accessed 2026-12-11).
[^iam]: Amazon Web Services, *Security best practices in IAM*, AWS Identity and Access Management User Guide. https://docs.aws.amazon.com/IAM/latest/UserGuide/best-practices.html (accessed 2026-12-11).
[^oidc]: GitHub, *OpenID Connect*, GitHub Docs. https://docs.github.com/en/actions/concepts/security/openid-connect (accessed 2026-12-11).
[^imds]: Amazon Web Services, *Use the Instance Metadata Service to access instance metadata*, Amazon EC2 User Guide. https://docs.aws.amazon.com/AWSEC2/latest/UserGuide/configuring-instance-metadata-service.html (accessed 2026-12-11).
