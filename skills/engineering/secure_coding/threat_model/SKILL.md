---
name: threat_model
description: >
  Run a short threat model on a new feature, service or design change and
  turn the findings into testable requirements. Use at design time, before
  building anything that handles user data, authentication, uploads, outbound
  requests or a new trust boundary.
sensitivity: public
wiki:
  - ../../../../wiki/engineering/secure_coding/threat_modeling.md
  - ../../../../wiki/engineering/secure_coding/secure_defaults_and_least_privilege.md
external: []
---

# Threat Model a Change

**Use this when:** a feature adds a new input, a new data store, a new caller, an outbound request, or a new privilege level. Scope: universal. Skip for pure refactors that change none of those.

## Rules
- Answer four questions, in writing: what are we working on, what can go wrong, what will we do about it, did we do enough.
- The model lives in the repository (a `docs/threat-model.md` or the design doc), not in a chat or slide.
- Every threat gets a response: mitigate, eliminate, transfer or accept. "Accept" names who accepted it.
- Every mitigation becomes a requirement a test or a reviewer can check.
- Prefer eliminating a risky feature over defending it (fetch-any-URL, run-user-command, upload-any-type).
- Defaults: deny access unless a rule allows it; least privilege for every process and credential; fail closed on error.

## Steps
1. Draw the data flow: external actors, processes, data stores, data flows, and a dashed line at every trust boundary (browser to API, API to third party, upload to worker).
2. For each component, flow and boundary, ask the six STRIDE prompts: spoofing, tampering, repudiation, information disclosure, denial of service, elevation of privilege.
3. Write every plausible threat down before ranking any.
4. Add the usual extras for this stack: object-level access (can user A reach user B's object), server-side fetches of user URLs, secrets in config and logs, third-party dependencies and the build.
5. Choose a response per threat. Write the requirement in checkable form ("every document read filters by owner"), not "access control is secure".
6. Record what tests or review cover each requirement. Open an issue for each unbuilt mitigation.
7. Have someone who did not draw it read the diagram against the real system.

## Decisions
- If the change adds a trust boundary, a data class, or a way in → update the model in the same change.
- If a threat needs a control the team cannot build now → accept it in writing with an owner, or cut the feature.
- If the system is large → one overview diagram plus one per component; model the parts that handle authentication, access control and money first.
- If two techniques seem needed (STRIDE plus attack trees for one high-value goal) → say why in the model; do not add techniques to look thorough.
- If unsure → grill the maintainer.
