---
name: deploy_redirector
description: >
  Choose and document a redirector that fronts C2 or a delivery server on an
  authorized engagement, framed around the detection it invites and the record
  the client receives. Use when an engagement places an intermediary host and you
  need to decide its type and capture how it could be fingerprinted.
sensitivity: public
wiki:
  - ../../../../wiki/offensive_security/c2_and_infrastructure/redirectors.md
  - ../../../../wiki/offensive_security/c2_and_infrastructure/domain_fronting_and_cdn.md
  - ../../../../wiki/offensive_security/c2_and_infrastructure/staging_and_delivery_servers.md
external:
  - path: ../../../engineering/infrastructure/README.md
    by: author
    summary: >
      Engineering infrastructure skills for provisioning hosts as code. This
      skill defers the build mechanics there and keeps the offensive/defensive
      framing here.
---

# Deploy Redirector

**Use this when:** an engagement will put an intermediary host between the target and the real C2 or delivery server, and you need to choose its type, understand its limits, and document how a defender could fingerprint it.

**Gate — work within scope.** Only against systems and people you are authorized in writing to test, within the agreed scope and rules of engagement. Read the engagement scope file first ([work_within_scope](../../methodology/work_within_scope/SKILL.md)); third-party hosting and CDNs need their own named permission in the file.

## Rules
- **The deliverable is detections, not just concealment.** For each redirector, record what it forwarded, what it decoyed non-matching traffic to, its front's TLS/JARM fingerprint, and its domain's age and resemblance — each line is a detection the client can build ([redirectors](../../../../wiki/offensive_security/c2_and_infrastructure/redirectors.md)).
- **Know the type's limit.** A dumb-pipe forwarder only hides the server's address and will relay a defender's probe straight through; a filtering redirector's conditional behavior is itself a hunting signal. Neither is "safe"; each trades one detection for another.
- **Fronting claims must be current.** Do not assume domain fronting works against any CDN; CDN enforcement changed after 2018 and keeps changing ([domain_fronting_and_cdn](../../../../wiki/offensive_security/c2_and_infrastructure/domain_fronting_and_cdn.md)). Verify the current state against the provider, and record whether the SNI/Host mismatch was inspectable.
- **Register the redirector** with the deconfliction contact like any other asset.
- **Provisioning is engineering.** Use the [engineering infrastructure](../../../engineering/infrastructure/README.md) methods (e.g. `terraform-offsec`-style infrastructure as code) for the build; this skill covers the choice and the detection record.

## Steps
1. Confirm scope covers the intermediary host and, if serverless or CDN-backed, the third-party provider.
2. Decide the type (dumb-pipe vs. filtering; dedicated host vs. serverless vs. CDN-fronted) by the environment and the detection the engagement means to exercise.
3. Note, before use: the front's TLS fingerprint, the domain's age and resemblance, and — for a filtering redirector — what non-matching traffic is sent to.
4. Register the asset with the deconfliction contact and log it.
5. For the report, write the detection record for each redirector per the Rules above, including whether a defender could have followed the hop to the server.

## Decisions
- If the choice is a dumb pipe → document it as low-friction for defenders and rely on it only to buy time, not to stop investigation.
- If domain fronting is being considered → verify current CDN behavior first; if unverified, do not count on it and note the uncertainty.
- If the build requires engineering work → hand it to the [engineering infrastructure](../../../engineering/infrastructure/README.md) methods.
- If unsure → grill the maintainer.
