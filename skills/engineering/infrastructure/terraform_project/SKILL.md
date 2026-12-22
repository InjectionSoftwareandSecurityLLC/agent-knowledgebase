---
name: terraform_project
description: >
  Set up and change a Terraform or OpenTofu project: layout, pinned versions,
  remote locked state, a reviewed plan before apply, and safe refactors. Use
  when creating or modifying infrastructure as code for any cloud.
sensitivity: public
wiki:
  - ../../../../wiki/engineering/infrastructure/infrastructure_as_code.md
  - ../../../../wiki/engineering/infrastructure/cloud_networking_and_identity.md
external: []
---

# Terraform / OpenTofu Project

**Use this when:** creating or changing infrastructure with Terraform or OpenTofu. `tofu` takes the same commands as `terraform`; use whichever the project already uses.

## Rules
- **Layout:** `versions.tf` (required versions, backend), `variables.tf`, `main.tf`, `outputs.tf`; modules under `modules/<name>/`. One state per lifecycle and owner, not one for everything.
- **Pin the tool and providers:** `required_version` and `required_providers` with version constraints; commit `.terraform.lock.hcl`.
- **State is remote, encrypted and locked** before a second person or any automation touches the project. For the S3 backend set `encrypt = true` and `use_lockfile = true` (DynamoDB locking is deprecated).
- **State and plan files are secrets.** Never commit them; `.gitignore` has `*.tfstate*`, `.terraform/`, `*.tfplan`.
- **No credentials in code or variables files.** Providers read roles or environment; CI uses OIDC federation, not stored keys.
- **Security-relevant variables have no permissive default.** An admin source range variable has no `default`, never `0.0.0.0/0`.
- **No `most_recent` image lookups in production.** Pin an image ID or a version filter, so a plan does not change by itself.
- **Apply only a saved, reviewed plan** in automation: `plan -out=tfplan`, review, `apply tfplan`.
- **Renames use `moved` blocks;** existing resources come in with `import` blocks. Never hand-edit state.
- **Modules only when two callers need the same shape.** No module that forwards every argument of one resource.
- **Tags/labels** on everything that supports them: owner, project, environment.

## Steps
1. `terraform init` (add `-upgrade` only when intentionally moving provider versions).
2. `terraform fmt -recursive` and `terraform validate`.
3. `terraform plan -out=tfplan`; read every `destroy` and `must be replaced` line.
4. Review the plan in the pull request (paste the summary); apply the saved file.
5. After apply, run `terraform plan` again; it must report no changes.
6. Declare outputs for anything another project or the runbook needs; mark secrets `sensitive` (still stored in state).

## Decisions
- If a change replaces a database, disk or load balancer → stop; plan a migration or add `lifecycle { prevent_destroy = true }` and talk to the owner. (Deleting the resource block still destroys the object, even with `prevent_destroy`.)
- If a resource was created by hand → `import` block plus matching resource, then plan to zero diff.
- If a plan shows drift nobody made → find who changed it; don't just apply over it.
- If the state is large and slow → split by lifecycle and connect through outputs or data sources.
- If moving from Terraform to OpenTofu or back → follow that tool's migration guide and test with a small change first; don't mix versions on one state.
- If unsure → grill the maintainer.
