---
name: develop_target_osint
description: >
  Gather the human and organizational intelligence a social-engineering
  pretext needs, from public sources only. Use before building any pretext,
  phishing campaign, vishing script, or in-person approach.
sensitivity: public
wiki:
  - ../../../../wiki/offensive_security/social_engineering/osint_for_social_engineering.md
  - ../../../../wiki/offensive_security/social_engineering/influence_and_pretexting.md
external: []
---

# Develop Target OSINT

**Use this when:** an engagement's scope includes any social-engineering work, before a single pretext, email, or call is drafted.

## Rules
- Only against people and organizations named in the engagement's written scope ([work_within_scope](../../methodology/work_within_scope/SKILL.md)). Run against the general public is not in scope just because it's public.
- Collect from public sources only: social media, search engines, code repositories, the organization's own site, business filings. No intrusive techniques (this is reconnaissance, not access).
- Keep collected intelligence in the engagement workspace, never in this knowledgebase — only the abstracted method comes back here.
- Separate what's verified from what's inferred; a pretext built on a guess that turns out wrong burns the engagement's credibility with the target.

## Steps
1. Confirm the target individuals/organization are named in the written scope before collecting anything about them.
2. Gather identity information: names, roles, email format, public social profiles.
3. Gather organization information: structure, vendors, ticketing/IT process names, business tempo (what's happening right now — an audit, open enrollment, a rollout).
4. Search code repositories the organization or its employees maintain for employee names, internal tool names, and accidentally exposed detail.
5. Cross-check each fact against a second source before using it in a pretext; a stale LinkedIn title is a common tell.
6. Log what was found and where, so the report can show the client exactly what was exposed and how it was found.

## Decisions
- If a useful detail falls outside the named scope (a contractor, a family member, an unrelated subsidiary) → leave it out and flag it to the client as a finding, don't use it.
- If public sources don't answer a question the pretext needs → say the pretext can't rely on that detail rather than guessing.
- If the OSINT itself (e.g. a leaked credential found in a public repo) is independently a security finding → report it immediately, don't wait for the social-engineering phase to finish.
- If unsure → grill the maintainer.
