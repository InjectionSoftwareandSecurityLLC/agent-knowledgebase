---
title: Infrastructure as Code with Terraform and OpenTofu
summary: How declarative infrastructure code, state, plans and modules fit together, what state holds and why it must be guarded, and where Terraform and OpenTofu differ.
sensitivity: public
skills:
  - ../../../skills/engineering/infrastructure/terraform_project/SKILL.md
external: []
last_verified: 2026-12-11
---

# Infrastructure as Code with Terraform and OpenTofu

> **In short:** You describe the infrastructure you want in configuration files; the tool compares that with its state, shows a plan, and applies only the difference. The state file is the part that bites: it maps your code to real objects, it often holds secrets in plain text, and two people writing it at once corrupt it, so keep it remote, locked and access-controlled.

Terraform and OpenTofu use the same configuration language and the same workflow. Terraform's current releases are in the 1.17 series, and OpenTofu is at 1.13.[^releases][^tofudocs] The rest of this page applies to both unless it says otherwise.

## Where they come from

OpenTofu is a fork of Terraform, created in response to HashiCorp's change of Terraform's licence from open source to the BUSL, and it is hosted by the Linux Foundation.[^faq] OpenTofu aims to keep compatibility with Terraform configurations, and while most code works unmodified, its migration guide recommends a staged process: back up state and code, install, initialise and verify, then test with a small change.[^migrate] Check any feature in the documentation of the tool you actually run. For instance, OpenTofu documents encryption of state and plan files at rest as a built-in feature, with a key from a passphrase or a key management system.[^enc]

## The loop: init, plan, apply

`init` downloads providers and modules and configures the backend. `plan` computes the difference between configuration and reality. `apply` carries it out. A plan run without `-out=FILE` is speculative, a description with no intent to apply, which suits reviewing a change before code review.[^plan] To apply exactly what was reviewed, save the plan with `-out` and apply that file; Terraform warns that a saved plan can hold sensitive values in cleartext, so it is a sensitive artifact.[^plan]

```bash
terraform init
terraform fmt -check -recursive
terraform validate
terraform plan -out=tfplan
terraform apply tfplan
```

(`tofu` takes the same commands.)

## State

Terraform stores state to map real-world resources to your configuration, keep metadata, and improve performance for large infrastructures.[^state] It expects a one-to-one mapping between configured resource instances and remote objects, which is why a resource created outside the tool needs to be imported rather than just declared.[^state] An `import` block names the resource's ID and the address it takes in state, and you write a matching `resource` block for it.[^import]

State holds more than IDs. State and plan files can include resource attributes that carry sensitive values such as initial database passwords or API tokens. Locally, state is a plaintext file that includes secret values you defined, and the documentation says to treat it as sensitive and exclude it from Git.[^sensitive] Marking a variable `sensitive` hides it in output but still stores it in both state and plan files, and `terraform output -json` or `-raw` prints it in plain text.[^sensitive]

For anything shared, use a remote backend with locking and encryption. Take the S3 backend: locking is opt-in via `use_lockfile`, and the older DynamoDB-based locking is deprecated and will be removed in a future minor version.[^s3] Locking exists so concurrent runs cannot both write.

```hcl
terraform {
  required_version = ">= 1.14"

  backend "s3" {
    bucket       = "example-tfstate"
    key          = "network/terraform.tfstate"
    region       = "eu-west-1"
    encrypt      = true
    use_lockfile = true
  }
}
```

## Modules

Every configuration has a root module, the files in its directory, and calls other modules with `module` blocks; those are child modules whose resources are added to your workspace.[^modules] The documentation's advice is to write reusable modules for collections of resources you provision repeatedly, such as networking for new environments.[^modules] The judgement worth adding: a module earns its place when two callers genuinely need the same shape. A module wrapping a single resource with every argument forwarded is only indirection.

## Lock file and versions

`terraform init` writes `.terraform.lock.hcl`, recording the provider versions chosen. The documentation says to include it in version control so changes to external dependencies go through code review.[^lock] Pin the tool itself with `required_version`, as above, so a teammate on a different release does not rewrite state in a newer format by accident. That consequence is a judgement; the docs define the constraint.

## Refactoring without destroying

Renaming a resource in code looks, to the tool, like deleting one object and creating another. A `moved` block declares the rename: before planning, Terraform checks state for an object at the `from` address and renames it to `to`, so the plan does not recreate it.[^moved]

```hcl
moved {
  from = aws_instance.web
  to   = aws_instance.app
}
```

## What bites

- **Applying an unreviewed plan.** Plan and apply as separate commands against a changing world can differ; apply a saved plan in automation.
- **State in the repository.** It contains secrets, and a local file offers no locking.
- **Drift.** Someone changes a resource in the console; the next plan reverts it. Decide which side is authoritative.
- **Skimming the plan.** A change that forces replacement of a database or disk is data loss. Read the plan's destroy and replace lines before every apply.
- **One giant state.** A single state for everything makes every plan slow and every mistake wide. Split by lifecycle and ownership, and connect with outputs.

For where state backups and recovery fit, see [backups and recovery](backups_and_recovery.md); for the cloud objects you will declare, [cloud networking and identity](cloud_networking_and_identity.md).

## References

[^releases]: HashiCorp, *Terraform Versions*, HashiCorp Releases. https://releases.hashicorp.com/terraform/ (accessed 2026-12-11).
[^tofudocs]: OpenTofu project, *Documentation*. https://opentofu.org/docs/ (accessed 2026-12-11).
[^faq]: OpenTofu project, *FAQ*. https://opentofu.org/faq/ (accessed 2026-12-11).
[^migrate]: OpenTofu project, *Migrating to OpenTofu from Terraform*. https://opentofu.org/docs/intro/migration/ (accessed 2026-12-11).
[^enc]: OpenTofu project, *State and Plan Encryption*. https://opentofu.org/docs/language/state/encryption/ (accessed 2026-12-11).
[^plan]: HashiCorp, *terraform plan command reference*, Terraform documentation. https://developer.hashicorp.com/terraform/cli/commands/plan (accessed 2026-12-11).
[^state]: HashiCorp, *State*, Terraform documentation. https://developer.hashicorp.com/terraform/language/state (accessed 2026-12-11).
[^import]: HashiCorp, *Import resources overview*, Terraform documentation. https://developer.hashicorp.com/terraform/language/import (accessed 2026-12-11).
[^sensitive]: HashiCorp, *Manage sensitive data*, Terraform documentation. https://developer.hashicorp.com/terraform/language/state/sensitive-data (accessed 2026-12-11).
[^s3]: HashiCorp, *Backend Type: s3*, Terraform documentation. https://developer.hashicorp.com/terraform/language/backend/s3 (accessed 2026-12-11).
[^modules]: HashiCorp, *Modules overview*, Terraform documentation. https://developer.hashicorp.com/terraform/language/modules (accessed 2026-12-11).
[^lock]: HashiCorp, *Dependency Lock File*, Terraform documentation. https://developer.hashicorp.com/terraform/language/files/dependency-lock (accessed 2026-12-11).
[^moved]: HashiCorp, *moved block reference*, Terraform documentation. https://developer.hashicorp.com/terraform/language/block/moved (accessed 2026-12-11).
