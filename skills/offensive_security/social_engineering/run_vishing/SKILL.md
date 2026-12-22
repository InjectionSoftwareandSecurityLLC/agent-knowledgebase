---
name: run_vishing
description: >
  Run an authorized vishing (voice phishing) call or campaign against a
  scoped target list. Use when an engagement's scope calls for a voice
  social-engineering assessment, including callback phishing and MFA-prompt
  pretexts.
sensitivity: public
wiki:
  - ../../../../wiki/offensive_security/social_engineering/vishing.md
  - ../../../../wiki/offensive_security/social_engineering/influence_and_pretexting.md
external: []
---

# Run Vishing

**Use this when:** the engagement's written scope and rules of engagement cover a voice-channel social-engineering assessment.

## Rules
- Only against numbers/people named in the engagement's written scope ([work_within_scope](../../methodology/work_within_scope/SKILL.md)), and only within the ROE's agreed role boundaries (e.g. posing as generic IT support vs. a specific named employee, law enforcement, or a regulator — the last two are typically off-limits unless the ROE says otherwise).
- Build the pretext first with [craft_pretext](../craft_pretext/SKILL.md); have the rehearsed answer for a request to speak to a manager, or to call back later, ready before the first call.
- Confirm with the client in advance whether caller-ID spoofing is authorized for this engagement, and if so, what number it will show.
- Never push a target past a firm refusal or a stated company verification policy; a target who insists on calling back through a known-good number before complying is a successful control, not a failed call — log it as such.
- Where an MFA-prompt pretext is in scope, stop at the point the engagement's ROE defines as proven (e.g. the target agreeing verbally to approve a prompt) rather than actually completing a live authentication bypass unless that step is explicitly authorized.

## Steps
1. Confirm the call list, allowed roles, and any caller-ID terms against the written scope before dialing.
2. Script the call from the pretext: opening line, the ask, and the fallback response to likely pushback.
3. Place the call; note the outcome (refused, complied, requested verification, reported to security) and timestamp it.
4. If the pretext leads to a follow-on step (installing a tool, approving an MFA prompt, visiting a link), stop at the boundary the ROE sets and record how far the target went.
5. Log every call's outcome for the report, including refusals — a high refusal rate is itself a finding.
6. Debrief per the engagement's reporting process — see [write_report](../../reporting/write_report/SKILL.md) and [run_debrief](../../reporting/run_debrief/SKILL.md).

## Decisions
- If a target asks to verify through a channel the pretext doesn't control (calling the company's published number back) → that's the defense working; end the call and log it as a pass for the target.
- If the pretext would need impersonating a specific real, named individual → get explicit written sign-off first, or use a generic role instead.
- If a call goes further than the ROE's defined stopping point by accident → stop immediately, note it, and report it to the engagement lead before continuing any further calls.
- If unsure → grill the maintainer.
