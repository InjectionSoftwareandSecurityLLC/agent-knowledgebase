---
name: gain_external_foothold
description: >
  Turn a recon finding — a public-facing weakness, an exposed remote-access
  service, or an already-valid credential — into an actual session or
  foothold on the target. Use once recon has produced a specific candidate
  and the engagement's objective is initial access rather than further
  enumeration.
sensitivity: public
wiki:
  - ../../../../wiki/offensive_security/initial_access/exploiting_external_services.md
  - ../../../../wiki/offensive_security/initial_access/valid_accounts_and_credential_access.md
external: []
---

# Gain External Foothold

**Use this when:** recon has already produced a specific candidate — an internet-facing application with a known weakness, an exposed remote-access service, or a credential believed to be valid — and the next step is to use it to get in.

## Rules
- Only against systems/people you are authorized in writing to test, within the agreed scope and rules of engagement ([work_within_scope](../../methodology/work_within_scope/SKILL.md)). Confirm the specific host, service and credential are each named in scope before touching any of them — a shared or third-party-hosted asset needs its own named permission.
- Confirm the finding is real before acting on it against the live target: validate a suspected weakness, an exposed service, or a credential's validity in the least intrusive way available (a lab replica, a passive check) before the action that actually uses it.
- Don't bring down or degrade a production service to prove a weakness is exploitable; a successful low-impact proof is enough, per [work_within_scope](../../methodology/work_within_scope/SKILL.md#rules).
- If the target resolves to something other than what's listed in scope (a different owner, a shared host, a CDN in front of it) → stop, record it, and send it to the engagement contact rather than proceeding.
- Treat any credential used or obtained this way as the client's data under the engagement's data-handling terms.

## Steps
1. Confirm which case this is: a software weakness in a public-facing application ([exploiting_external_services](../../../../wiki/offensive_security/initial_access/exploiting_external_services.md#exploit-public-facing-application)), an exposed remote-access service that needs a credential or needs none at all ([exploiting_external_services](../../../../wiki/offensive_security/initial_access/exploiting_external_services.md#external-remote-services)), or a valid account ([valid_accounts_and_credential_access](../../../../wiki/offensive_security/initial_access/valid_accounts_and_credential_access.md)).
2. For a public-facing weakness: confirm the weapon­ized exploit or technique is already built and tested (the *exploitation* subdomain's job) before using it against the scoped target; this skill is the "use it" step, not the "build it" step.
3. For an exposed remote-access service: confirm whether it requires authentication. If it does, pair with step 4. If it doesn't (an exposed API, dashboard or management interface), connect only far enough to confirm access, then stop and record it as a finding before going further, unless the rules of engagement specifically authorize deeper action.
4. For a valid account: confirm the credential actually works against the specific in-scope service before relying on it for anything further; a credential valid on one system is not proof it's valid, or authorized to use, elsewhere.
5. Log the successful foothold: target, method, timestamp, and what access it actually grants.
6. Hand off: a running payload that needs to call out goes to [payload_handoff_to_c2](../../../../wiki/offensive_security/initial_access/payload_handoff_to_c2.md); a usable session is itself the foothold and feeds whatever the engagement's next objective is.

## Decisions
- If the weakness or service was found on a cloud or containerized asset → check whether it leads to the underlying instance, container host, or cloud API before treating it as "just" application access — see [exploiting_external_services](../../../../wiki/offensive_security/initial_access/exploiting_external_services.md#exploit-public-facing-application).
- If the account appears to belong to someone no longer with the organization → still treat it as in scope only if the account itself is scoped; don't assume a dormant account is fair game by default.
- If the only way to confirm a weakness works is to actually exploit it live → get explicit, written sign-off for that specific action before doing it.
- If unsure → grill the maintainer.
