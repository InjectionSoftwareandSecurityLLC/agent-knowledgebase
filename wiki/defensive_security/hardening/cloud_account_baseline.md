---
title: Cloud Account Baseline
summary: "The account-level controls to set once on an AWS (or GCP, Azure or small-VPS) account: lock down the root or owner login, require MFA, turn on organization-wide audit logging, alert on spend and root use, restrict regions, block public buckets, and scope API tokens."
sensitivity: public
skills:
  - ../../../skills/defensive_security/hardening/secure_cloud_account/SKILL.md
external: []
last_verified: 2026-12-19
---

# Cloud Account Baseline

> **In short:** Most cloud compromises start at the account, not the server: a stolen root login, a leaked access key, a bucket made public. Lock the root or owner identity behind MFA and stop using it, give people temporary credentials instead of long-lived keys, turn on audit logging for the whole organization, alert on unusual spend, restrict which regions can be used, and block public storage at the account level. The reference is the CIS Foundations Benchmark for your provider.

An account's controls apply to everything inside it, so they are the cheapest place to buy safety. This page is the baseline for a new or inherited account; day-to-day permissions are in [workload_identity](../identity_and_access/workload_identity.md), networking in [cloud_networking_and_identity](../../engineering/infrastructure/cloud_networking_and_identity.md). AWS is the main example, with the GCP, Azure and small-VPS equivalents noted briefly.

## The reference

The Center for Internet Security publishes a Foundations Benchmark for each major cloud. Its Benchmarks page lists *Amazon Web Services Foundations* (version 7.1.0), *Google Cloud Platform Foundation* (5.0.1) and *Microsoft Azure Foundations* (7.0.0) as of 2026-12-19, alongside service-specific benchmarks (for example AWS Storage Services and AWS Compute Services).[^cis] Use the Foundations benchmark for your provider as the checklist; the rest of this page explains the items that matter most for a small team.

## 1. Lock down the root identity

Every AWS account has a root user with complete access to all resources. AWS's guidance: "Instead of accessing the root user, create an administrative user for everyday tasks", and use temporary credentials for people rather than IAM users with long-term passwords and access keys.[^aws-root] The steps:

- **MFA on root**, ideally more than one device (up to eight can be registered); AWS says all account types require it, and that MFA must be registered within 14 days of the first sign-in attempt.[^aws-root] A FIDO hardware security key is one supported type, which suits phishing resistance ([phishing_resistant_authentication](../identity_and_access/phishing_resistant_authentication.md)).
- **No access keys for the root user.** It is one of the documented root best practices.[^aws-root]
- **A strong unique password and a group email address** for the root login, and restricted access to the account-recovery email and phone, so no one person controls both recovery channels.[^aws-root]
- **In an organization**, AWS recommends removing root credentials from member accounts, or applying a service control policy that denies root actions there.[^aws-root]
- **Alert on root use.** AWS recommends monitoring and alerting on sign-in and use of root credentials, for example with an Amazon CloudWatch or EventBridge rule.[^aws-root]

Then run daily work through IAM Identity Center or roles; see [phishing_resistant_authentication](../identity_and_access/phishing_resistant_authentication.md) and [workload_identity](../identity_and_access/workload_identity.md).

## 2. Audit logging, organization-wide

**AWS CloudTrail.** The default *event history* is "a viewable, searchable, downloadable, and immutable record of the past 90 days of management events in an AWS Region", recorded per region, and separate from any trails you create.[^ct-history] That is a start, but 90 days and one region at a time is too little for an investigation. Create a trail that outlives it: with AWS Organizations, "you can create a trail that logs all events for all AWS accounts in that organization", called an organization trail.[^ct-org] Console-created organization trails are multi-Region trails.[^ct-org] Deliver the trail to a bucket in a separate, locked-down logging account so that a compromised workload account cannot erase its own tracks. What to alert on is in [security_logging_and_monitoring](../detection_and_monitoring/security_logging_and_monitoring.md).

**GCP and Azure equivalents.** Google Cloud's Admin Activity audit logs "are always written; you can't configure, exclude, or disable them", while Data Access logs must be enabled.[^gcp-audit] Azure's activity log retains events for 90 days, after which they are deleted unless you send them elsewhere with a diagnostic setting.[^azure-log]

## 3. Spend as an intrusion signal

Unexpected compute or data transfer is one way stolen credentials show up, so cost alerts double as intrusion alerts. AWS Budgets can track "a monthly cost budget with a fixed target amount to track all costs associated with your account", alerting on actual and forecast spend.[^budgets] AWS Cost Anomaly Detection "uses machine learning models to detect and alert on anomalous spend patterns in your deployed AWS services."[^anomaly] Set both, send the alerts somewhere you read, and treat an unexpected jump as a possible incident ([incident_response_lifecycle](../incident_response/incident_response_lifecycle.md)).

## 4. Restrict regions and services

Resources created in a region you never look at can go unnoticed. In an organization, a service control policy can deny requests outside the regions you use. AWS's `aws:RequestedRegion` condition key exists so you can "control which Regions can be requested."[^cond-keys] SCPs are "meant to be used as coarse-grained guardrails, and they don't directly grant access", and AWS says to test them thoroughly in a separate organization or OU before attaching.[^scp]

```json
{
  "Version": "2012-10-17",
  "Statement": [{
    "Sid": "DenyOutsideAllowedRegions",
    "Effect": "Deny",
    "NotAction": ["iam:*", "organizations:*", "sts:*", "support:*", "budgets:*", "ce:*"],
    "Resource": "*",
    "Condition": {"StringNotEquals": {"aws:RequestedRegion": ["eu-west-1", "us-east-1"]}}
  }]
}
```

The `NotAction` list exempts global services that are not tied to a region; adjust it to the services you use, and keep `us-east-1` allowed if you use global services that live there. On Google Cloud the equivalent is the `constraints/gcp.resourceLocations` organization-policy constraint.[^gcp-loc]

## 5. Block public storage

By default, new S3 buckets, access points and objects "don't allow public access", but users can change bucket policies and ACLs; S3 Block Public Access settings can be managed "at multiple levels: organization level (using AWS Organizations), account level, and bucket and access point level."[^s3-bpa] Turn it on at the account level so a single wrong bucket policy cannot publish data. Google Cloud's public access prevention does the same: when enforced, "no one can make data in applicable buckets public through IAM policies or ACLs."[^gcp-pap] Legitimately public assets (a static site) go in a separate bucket or account with a recorded exception.

<!-- check: skip: needs the AWS CLI and credentials -->
```bash
aws s3control put-public-access-block --account-id "$ACCOUNT_ID" \
  --public-access-block-configuration \
  BlockPublicAcls=true,IgnorePublicAcls=true,BlockPublicPolicy=true,RestrictPublicBuckets=true
```

## 6. Small-VPS providers

A VPS provider has no CloudTrail, but the same ideas apply to its control panel and API:

- **2FA on the console.** DigitalOcean: "We strongly recommend enabling 2FA on all DigitalOcean accounts."[^do-2fa]
- **Scoped, expiring API tokens.** DigitalOcean tokens "function like passwords", can be given an expiration, and custom scopes let you grant "only the permissions the token needs".[^do-token] Hetzner Cloud tokens come as Read or Read & Write per project, and cannot be viewed again after creation.[^hetzner-token] Keep tokens in a secret store, not in the repository ([secrets_management](../../engineering/secure_coding/secrets_management.md)); use read-only tokens for monitoring.
- **One project or team per environment**, so a token for staging cannot touch production.
- **Backups and snapshots kept out of reach of the same token** that can delete the server; see [backups_and_recovery](../../engineering/infrastructure/backups_and_recovery.md). A token that can delete the server and its only snapshot is a ransom path.
- **Provider firewall as the first layer**, with the host firewall second ([network_segmentation](../network_defense/network_segmentation.md)).

## Common traps

- **Root used for convenience**, or its access keys still existing from the first day.
- **A trail in the same account it protects**, deletable by whoever owns that account.
- **Alerts that go to an unread inbox.**
- **Public-bucket checks done per bucket** instead of blocking at the account.
- **Region restrictions that break a global service.** Test the SCP in a sandbox OU first.
- **Long-lived keys in CI.** Use short-lived federation instead ([workload_identity](../identity_and_access/workload_identity.md)).

## Further reading

- CIS Foundations Benchmark for your cloud, the full item list.
- AWS *Root user best practices*, the complete root checklist.
- [cloud_networking_and_identity](../../engineering/infrastructure/cloud_networking_and_identity.md) for the identity model these controls sit on.

## References

[^cis]: Center for Internet Security, *CIS Benchmarks*. https://www.cisecurity.org/cis-benchmarks (accessed 2026-12-19).
[^aws-root]: Amazon Web Services, *Root user best practices for your AWS account*, AWS IAM User Guide. https://docs.aws.amazon.com/IAM/latest/UserGuide/root-user-best-practices.html (accessed 2026-12-19).
[^ct-history]: Amazon Web Services, *Working with CloudTrail event history*, AWS CloudTrail User Guide. https://docs.aws.amazon.com/awscloudtrail/latest/userguide/view-cloudtrail-events.html (accessed 2026-12-19).
[^ct-org]: Amazon Web Services, *Creating a trail for an organization*, AWS CloudTrail User Guide. https://docs.aws.amazon.com/awscloudtrail/latest/userguide/creating-trail-organization.html (accessed 2026-12-19).
[^gcp-audit]: Google Cloud, *Cloud Audit Logs overview*, Cloud Logging documentation. https://cloud.google.com/logging/docs/audit (accessed 2026-12-19).
[^azure-log]: Microsoft, *Activity log in Azure Monitor*, Microsoft Learn. https://learn.microsoft.com/en-us/azure/azure-monitor/platform/activity-log (accessed 2026-12-19).
[^budgets]: Amazon Web Services, *Managing your costs with AWS Budgets*, AWS Cost Management User Guide. https://docs.aws.amazon.com/cost-management/latest/userguide/budgets-managing-costs.html (accessed 2026-12-19).
[^anomaly]: Amazon Web Services, *Detecting unusual spend with AWS Cost Anomaly Detection*, AWS Cost Management User Guide. https://docs.aws.amazon.com/cost-management/latest/userguide/manage-ad.html (accessed 2026-12-19).
[^cond-keys]: Amazon Web Services, *AWS global condition context keys*, AWS IAM User Guide. https://docs.aws.amazon.com/IAM/latest/UserGuide/reference_policies_condition-keys.html (accessed 2026-12-19).
[^scp]: Amazon Web Services, *Service control policy examples*, AWS Organizations User Guide. https://docs.aws.amazon.com/organizations/latest/userguide/orgs_manage_policies_scps_examples_general.html (accessed 2026-12-19).
[^gcp-loc]: Google Cloud, *Restrict resource locations*, Organization Policy documentation. https://cloud.google.com/resource-manager/docs/organization-policy/defining-locations (accessed 2026-12-19).
[^s3-bpa]: Amazon Web Services, *Blocking public access to your Amazon S3 storage*, Amazon S3 User Guide. https://docs.aws.amazon.com/AmazonS3/latest/userguide/access-control-block-public-access.html (accessed 2026-12-19).
[^gcp-pap]: Google Cloud, *Public access prevention*, Cloud Storage documentation. https://cloud.google.com/storage/docs/public-access-prevention (accessed 2026-12-19).
[^do-2fa]: DigitalOcean, *How to Manage Two-Factor Authentication for DigitalOcean Accounts*. https://docs.digitalocean.com/products/accounts/security/2fa/ (accessed 2026-12-19).
[^do-token]: DigitalOcean, *How to Create a Personal Access Token*. https://docs.digitalocean.com/reference/api/create-personal-access-token/ (accessed 2026-12-19).
[^hetzner-token]: Hetzner, *Generating an API token*, Hetzner Docs. https://docs.hetzner.com/cloud/api/getting-started/generating-api-token/ (accessed 2026-12-19).
