---
name: password_spray
description: >
  Run a password-spraying attack: one password (or a small set) against many
  accounts, paced to stay under the target's lockout threshold, using
  3ndG4me's spray_wrapper over an underlying spray tool. Use when the
  engagement's scope calls for a spray against an authentication endpoint.
sensitivity: public
wiki:
  - ../../../../wiki/offensive_security/credentials/password_spraying.md
  - ../../../../wiki/offensive_security/credentials/brute_forcing.md
external: []
---

# Password Spray

**Use this when:** the engagement's rules of engagement call for a password-spray test against a login endpoint (cloud identity, VPN, webmail, SSO) rather than a single-account brute force.

## Rules
- Only against systems/people you are authorized in writing to test, within the agreed scope and rules of engagement ([work_within_scope](../../methodology/work_within_scope/SKILL.md)).
- **Lockout-safety is a hard check, not a judgment call.** Before the first attempt, the lockout threshold and the reset window for the target environment must be known — from the scope file, the client's provided policy, or a direct question to the contact. No stated policy → treat it as the tightest plausible one (commonly 3–5 failures) and pace accordingly; never assume "it's probably lenient."
- Keep the password list short and high-confidence (see [generate_wordlist](../generate_wordlist/SKILL.md)). A spray with a long list defeats its own purpose — it turns back into a brute force, one account at a time, just with worse bookkeeping.
- Set the delay and attempt count so that the number of attempts any one account sees per reset window stays below the known (or assumed) lockout threshold, with margin.
- Log every attempt with its timestamp and source, per [work_within_scope](../../methodology/work_within_scope/SKILL.md)'s rule, so the client can separate the test's activity from anything else happening on the same accounts during the window.
- If any account locks or a user reports being locked out, stop the spray against that account population and notify the engagement contact — a lockout during a "safe" spray means the threshold or reset window was wrong, not that the pacing can be pushed further.

## Steps
1. Confirm the scope file lists the target authentication endpoint(s) and that spraying is an allowed action for them ([work_within_scope](../../methodology/work_within_scope/SKILL.md)).
2. Get or build the password list — short, targeted, generated with [generate_wordlist](../generate_wordlist/SKILL.md) (`spraygen`) — and the account/username list from the engagement's recon.
3. Establish the lockout threshold and reset window (ask the contact, or read any published policy); set attempts-per-window below it with margin.
4. Pick the underlying spray mechanism for the target protocol (e.g. `trevorspray` for a web/OAuth endpoint, `crackmapexec` for SMB/AD) and drive it through `spray_wrapper` (`3ndG4me/spray_wrapper`) so the delay and count are enforced rather than left to the underlying tool.
5. Run it: `python3 spray_wrapper.py -u <target> -p <passwords.txt> -e <users.txt> -t <tool> -a <attempts> -d <delay_seconds> [-x <proxy>]`.
6. Watch the run for lockout signals (an account that stops returning plain "invalid" responses, a changed error message, a client report) and halt that account's further attempts immediately if seen.
7. Record every valid credential found as the client's sensitive data per the engagement's handling terms, and hand it to the next authorized step under scope — never test it further than the engagement allows on your own initiative.

## Decisions
- If the lockout threshold is unknown and can't be gotten from the contact in time → use the tightest plausible assumption, not a convenient one.
- If the target has no visible lockout at all (never locks regardless of failures) → that absence is itself a finding; report it, and don't treat it as license to spray faster than a reasonable rate limit would also flag as abuse.
- If a valid credential belongs to an account outside the current scope (e.g. a shared service account touching an out-of-scope system) → stop, report it, and ask for a scope decision before using it further.
- If the task is actually a single-account password guess rather than a many-account spray → this skill's pacing assumptions don't transfer; a single-account guess has no account population to spread risk across, so the lockout math is different and stricter.
- If unsure → grill the maintainer.
