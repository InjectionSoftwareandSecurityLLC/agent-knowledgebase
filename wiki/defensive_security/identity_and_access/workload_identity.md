---
title: Workload Identity and Least-Privilege Cloud Access
summary: "How to replace long-lived cloud keys with short-lived credentials for CI jobs and servers (GitHub Actions OIDC to AWS and Google Cloud), how to write trust policies that admit only your jobs, and how to keep cloud permissions small."
sensitivity: public
skills:
  - ../../../skills/defensive_security/identity_and_access/least_privilege_cloud_iam/SKILL.md
external:
  - path: ../../engineering/infrastructure/cloud_networking_and_identity.md
    by: author
    summary: >
      The AWS identity model (roles and temporary credentials) in brief; this
      article goes deeper on trust policies for CI and on least privilege.
  - path: ../../engineering/secure_coding/secrets_management.md
    by: author
    summary: >
      Where secrets may live and how to rotate or revoke one; the static keys
      that federation replaces fall under it.
last_verified: 2026-12-19
---

# Workload Identity and Least-Privilege Cloud Access

> **In short:** Give pipelines and servers an identity the cloud can verify, and let the cloud hand them short-lived credentials, instead of storing a reusable key. The security then lives in two policies: a trust policy that admits only your exact jobs, and a permissions policy that lets them do only what they must.

A cloud access key in a CI secret is a password that never expires, works from anywhere, and is copied to every place that can read the secret. Workload identity federation replaces it: the platform signs a short-lived token describing the running job, and the cloud checks that token against a rule you wrote before issuing temporary credentials. This article covers GitHub Actions to AWS and Google Cloud, which is the common small-team case, then the permission hygiene that decides what a stolen session could do. The engineering-side overview is in [cloud networking and identity](../../engineering/infrastructure/cloud_networking_and_identity.md).

## What federation changes

GitHub's documentation lists the problems with stored cloud credentials: a hard-coded secret is another credential to manage, can be more widely accessible than intended, and may need duplicating between the cloud provider and GitHub.[^gh-oidc] With OpenID Connect (OIDC), you configure the trust on the cloud side and the workflow requests a short-lived token; the cloud's own authorization tools control what it can do, and the provider issues an access token "that is only valid for a single job, and then automatically expires".[^gh-oidc] Google's documentation says the same of its Workload Identity Federation: it grants workloads outside Google Cloud access "by using federated identities instead of service account keys", and service account keys are powerful credentials that can be a risk if not managed correctly.[^gcp-wif]

The flow, in GitHub's words: you establish a trust relationship in the cloud provider that lets specific workflows request tokens for a defined role; each job run gets an automatically generated OIDC token with claims describing it; the cloud validates the claims and returns a short-lived token for the duration of the job.[^gh-oidc]

## The trust policy is the security boundary

The cloud verifies the token's signature and then evaluates the claims against your conditions. Those conditions are the whole defence, because GitHub's OIDC issuer (`https://token.actions.githubusercontent.com`) is shared by every GitHub customer.[^gh-aws] Google's guide warns that GitHub, GitLab SaaS and HCP Terraform each use a single issuer URL across all organizations and some claims might not be unique to yours, so you must use an attribute condition that restricts access to tokens issued by your own organization.[^gcp-pipe] GitHub states the matching rule for AWS: define at least one condition, so that untrusted repositories cannot request access tokens for your cloud resources.[^gh-aws]

OWASP's workload identity cheat sheet gives the checklist:[^owasp-wif]

- Configure the exact trusted issuer (`iss`), expected audience (`aud`) and allowed subject (`sub`) or equivalent attributes, and have the provider validate signature and validity period as well.
- Restrict to the intended organization, repository and deployment context. Trusting a shared issuer alone can admit other tenants.
- Prefer immutable, non-reusable organization and repository identifiers where supported, rather than names another owner could acquire.
- Allow only the required branches, environments or workflows, and avoid wildcards that admit every repository or job context.
- Verify which claims the provider can enforce; a claim's presence in a token does not mean it is available as a policy condition.
- Require reviews for changes to trusted deployment workflow files.

Google adds why names are risky: using fields like `repository` and `repository_owner` increases the chances of cybersquatting and typosquatting attacks, because if you delete a repository or organization, someone may be able to claim the same name.[^gcp-pipe] GitHub's AWS page notes that repositories created after July 15, 2026 use an immutable default subject format that includes owner and repository IDs, and that your trust policy must match the format your repository uses.[^gh-aws]

### AWS: a trust policy for one environment

AWS recommends evaluating the `sub` condition key in the trust policy of any role that trusts GitHub's OIDC provider.[^gh-aws] This policy lets only jobs that run in the `prod` environment of one repository assume the role (the account number is a placeholder):

```json
{
  "Version": "2012-10-17",
  "Statement": [
    {
      "Effect": "Allow",
      "Principal": {
        "Federated": "arn:aws:iam::123456789012:oidc-provider/token.actions.githubusercontent.com"
      },
      "Action": "sts:AssumeRoleWithWebIdentity",
      "Condition": {
        "StringEquals": {
          "token.actions.githubusercontent.com:aud": "sts.amazonaws.com",
          "token.actions.githubusercontent.com:sub": "repo:octo-org/octo-repo:environment:prod"
        }
      }
    }
  ]
}
```

Prefer `StringEquals` on an exact subject. GitHub's own example of `StringLike` with `repo:octo-org/octo-repo:*` allows any branch, pull request merge branch or environment in that repository to assume the role.[^gh-aws] If you use an environment in the subject, GitHub recommends protection rules on the environment, such as limiting which branches and tags can deploy to it.[^gh-aws] OWASP makes the same point: the default environment-based subject does not contain the branch, so enforce the branch restriction through environment protection or another supported condition.[^owasp-wif]

### The workflow side

`id-token: write` lets the job request a token; it does not give write access to any resource.[^gh-aws] Set it on the job that needs cloud access, not the whole workflow.[^owasp-wif]

<!-- check: skip: needs GitHub Actions and an AWS role -->
```yaml
name: deploy
on:
  push:
    branches: [main]

permissions: {}            # nothing by default

jobs:
  deploy:
    runs-on: ubuntu-latest
    environment: prod      # protection rules live on this environment
    permissions:
      id-token: write      # request the OIDC token
      contents: read       # checkout
    steps:
      - uses: actions/checkout@v6
      - uses: aws-actions/configure-aws-credentials@e3dd6a429d7300a6a4c196c26e071d42e0343502
        with:
          role-to-assume: arn:aws:iam::123456789012:role/deploy-prod
          aws-region: eu-west-1
      - run: aws sts get-caller-identity
```

The pinned commit SHA for the credentials action is the one GitHub's AWS guide uses in its sample; pin to a full SHA you have reviewed, as [CI/CD hardening](../devsecops/README.md) explains.

### Google Cloud: an attribute condition

In a Workload Identity Federation provider for GitHub, map `google.subject` to `assertion.sub` at a minimum, map any claims you will use in conditions, and add a condition. Google's example restricts access to tokens from your organization, and optionally to a branch:[^gcp-pipe]

```text
assertion.repository_owner=='ORGANIZATION' && assertion.ref=='refs/heads/main'
```

Google lists `repository_id` and `repository_owner_id` as the unique identifiers you can map instead of names.[^gcp-pipe] Access can be granted directly to the federated principal (direct access) or through impersonation of a service account.[^gcp-wif]

## Federation does not make a compromised job safe

OWASP is direct: code running in an authorized job can use its identity and credentials, so keep untrusted pull request code out of jobs that can obtain production access.[^owasp-wif] Two further rules follow from the trust and permissions split:

- A tightly scoped trust policy does not compensate for an administrative deployment role. Grant the deploy job only the operations and resources it needs, with separate identities for production and non-production, and keep permission administration outside ordinary deployment roles so a compromised job cannot widen its own access.[^owasp-wif]
- Do not assume credentials expire when the job ends. Issued cloud credentials have their own lifetime (AWS temporary credentials stay valid until expiry unless access is disabled), so request the shortest lifetime that works, and never print tokens or put them in artifacts or caches.[^owasp-wif]

After you migrate, revoke the static keys you replaced and remove the pipeline copies, so they cannot bypass the federation restrictions.[^owasp-wif]

## Test and watch it

OWASP asks you to test the permitted deployment and also to verify that unauthorized repositories, branches and job contexts cannot obtain production credentials, repeating the checks after trust policy, claim format or workflow changes.[^owasp-wif] A simple CI check is a deliberately wrong job (a fork, a feature branch) that must fail to assume the role. Enable cloud audit events for token exchange and role use, correlate them with CI run records, alert on unexpected identities and on changes to federation trust or permissions, and plan how to stop new credential issuance if a job is compromised; removing a trust relationship alone does not guarantee existing sessions stop working.[^owasp-wif] See [security logging](../detection_and_monitoring/README.md) and [incident response](../incident_response/README.md).

## Servers and home hardware

Workloads outside a cloud can also avoid long-lived keys. AWS lists IAM Roles Anywhere (temporary credentials for an X.509 certificate from your own PKI), `AssumeRoleWithSAML` and `AssumeRoleWithWebIdentity`, with the caveat that you must deliver the credentials to the workload.[^iam] Google lists federation for workloads authenticating with X.509 certificates, on AWS or Azure, in pipelines, or from any OIDC or SAML provider.[^gcp-wif] For a VPS or a home machine the practical order is: a federated identity if the platform supports one; otherwise a narrowly scoped key stored per [secrets management](../../engineering/secure_coding/secrets_management.md), rotated, and watched.

## Keeping permissions small

AWS's IAM best practices give the working order:[^iam]

1. **People** use federation with an identity provider and temporary credentials by assuming roles; AWS recommends IAM Identity Center for central access. **Workloads** use IAM roles.
2. **Require MFA** wherever an IAM user or the root user still exists, and use phishing-resistant MFA such as passkeys and security keys where possible ([phishing-resistant authentication](phishing_resistant_authentication.md)).
3. **Where long-term keys are unavoidable**, update them when needed, such as when an employee leaves, and use last-accessed information to remove them safely.
4. **Apply least privilege.** Start from managed policies if you must, then reduce to customer-managed policies specific to the use case. IAM Access Analyzer can generate a policy from the access recorded in CloudTrail; test it before deploying.
5. **Review and remove** unused users, roles, permissions, policies and credentials, using last-accessed data.
6. **Use conditions** to narrow policies (for example, requests must use TLS), **verify public and cross-account access** with Access Analyzer, and **validate** new policies against its checks.
7. **Use guardrails** across accounts and permissions boundaries to delegate permission management within an account.

The root user is a special case: it can do everything, so the best practices are covered with admin accounts in [phishing-resistant authentication](phishing_resistant_authentication.md#the-accounts-that-can-take-over-everything). A new project's biggest wins, in order: no root keys, humans on SSO with MFA, CI on federation, deploy roles with no IAM or organization permissions, and a quarterly pass over last-accessed data.

## Traps that really bite

- A trust policy that checks only the audience, or uses `repo:org/*`, so any repository in the organization (or any fork workflow) can assume the role.
- Untrusted pull request code running in a job that can obtain production credentials.
- A deploy role with `AdministratorAccess` "to get it working", never trimmed.
- Static keys left in repository secrets after the migration.
- Trust conditions on a repository name that is later deleted and re-registered by someone else.
- Assuming that removing the trust relationship kills sessions already issued.

## Further reading

- OWASP, *Workload Identity Federation Cheat Sheet*: the checklist this article follows.
- GitHub, *OpenID Connect* and *Configuring OpenID Connect in Amazon Web Services*: claims and the sample trust policy.
- Google Cloud, *Configure Workload Identity Federation with deployment pipelines*: attribute mappings and conditions per CI system.
- AWS, *Security best practices in IAM*: the full list behind the short version above.

## References

[^gh-oidc]: GitHub, *OpenID Connect*, GitHub Docs. https://docs.github.com/en/actions/concepts/security/openid-connect (accessed 2026-12-19).
[^gh-aws]: GitHub, *Configuring OpenID Connect in Amazon Web Services*, GitHub Docs. https://docs.github.com/en/actions/how-tos/secure-your-work/security-harden-deployments/oidc-in-aws (accessed 2026-12-19).
[^gcp-wif]: Google Cloud, *Workload Identity Federation*, Identity and Access Management documentation. https://cloud.google.com/iam/docs/workload-identity-federation (accessed 2026-12-19).
[^gcp-pipe]: Google Cloud, *Configure Workload Identity Federation with deployment pipelines*, Identity and Access Management documentation. https://cloud.google.com/iam/docs/workload-identity-federation-with-deployment-pipelines (accessed 2026-12-19).
[^owasp-wif]: OWASP Cheat Sheet Series Team, *Workload Identity Federation Cheat Sheet*. https://cheatsheetseries.owasp.org/cheatsheets/Workload_Identity_Federation_Cheat_Sheet.html (accessed 2026-12-19).
[^iam]: Amazon Web Services, *Security best practices in IAM*, AWS Identity and Access Management User Guide. https://docs.aws.amazon.com/IAM/latest/UserGuide/best-practices.html (accessed 2026-12-19).
