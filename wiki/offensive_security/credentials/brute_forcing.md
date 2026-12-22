---
title: "Brute Forcing"
summary: "Password guessing against a live login one account at a time, why it is the riskiest of the four Brute Force sub-techniques for tripping a lockout, and what a defender's lockout and rate-limit policy actually does to it."
sensitivity: public
skills:
  - ../../../skills/offensive_security/credentials/password_spray/SKILL.md
external: []
last_verified: "2026-12-12"
---

# Brute Forcing

> **In short:** Brute forcing (ATT&CK's "password guessing") holds one account fixed and works through a list of candidate passwords. It is the most lockout-prone of the credential attacks, because every failed guess counts against the same account's failure counter. Whether it's usable at all depends on reading the target's lockout and rate-limit policy before the first attempt, not after the account locks.

ATT&CK describes password guessing as the no-prior-knowledge case: "Adversaries with no prior knowledge of legitimate credentials within the system or environment may guess passwords to attempt access to accounts. Without knowledge of the password for an account, an adversary may opt to systematically guess the password using a repetitive or iterative mechanism. An adversary may guess login credentials without prior knowledge of system or environment passwords during an operation by using a list of common passwords."[^t1110-001] It immediately flags the cost of getting the pace wrong: "Password guessing may or may not take into account the target's policies on password complexity or use policies that may lock accounts out after a number of failed attempts."[^t1110-001] And: "Guessing passwords can be a risky option because it could cause numerous authentication failures and account lockouts, depending on the organization's login failure policies."[^t1110-001] This is the sub-technique with the least room for error, of the four.

## The loop that makes it risky

Brute forcing holds the account fixed and varies the password — the maintainer's `smb_brute.py` and `login_attack_brute.py` scripts show the plain form of this: an outer loop over the user file and an inner loop over the entire password file, with every password tried against each user before moving to the next.[^brute-src] Contrast that with the password-spraying scripts in the same repository, [`smb_spray.py` and `login_attack_spray.py`](password_spraying.md#why-the-loop-order-is-the-whole-technique), which swap the loop order and add a delay — the two pairs of scripts are otherwise nearly identical, which is useful for seeing exactly what changes between the two techniques and nothing else.

Notably, the brute-force scripts in that source have no delay or attempt counter at all: `login_attack_brute.py` fires every password in the list at the target account back to back.[^brute-src] That's intentional for illustrating the bare mechanism, but it's also exactly the shape that trips a lockout policy fastest; a real engagement brute force needs the pacing discussed below layered on top.

## Account lockout and rate-limit awareness

OWASP's Authentication Cheat Sheet describes account lockout from the defending side: "The most common protection against these attacks is to implement account lockout, which prevents any more login attempts for a period after a certain number of failed logins. The counter of failed logins should be associated with the account itself, rather than the source IP address, in order to prevent an attacker from making login attempts from a large number of different IP addresses."[^auth-cs] That per-account counting is precisely why brute forcing a single account is risky and spraying across many accounts is comparatively safer — the defense in question watches each account's own failure count, not the attacker's overall volume.

The same guide names the controls a brute-force attempt actually has to get past or work around: account lockout thresholds and durations, and — described as "by far the best defense against the majority of password-related attacks, including brute-force attacks" — multi-factor authentication, which Microsoft's analysis (cited by OWASP) suggests "would have stopped 99.9% of account compromises."[^auth-cs] ATT&CK's own mitigation guidance for password guessing names the same lever from the defender's side and its failure mode: "Set account lockout policies after a certain number of failed login attempts to prevent passwords from being guessed. Too strict a policy may create a denial of service condition and render environments un-usable, with all accounts used in the brute force being locked-out."[^t1110-001-mit] That last clause matters operationally too: a brute force run against a batch of accounts under a strict lockout policy can lock out real users as a side effect, which is itself a finding to report, not just a risk to the tester.

Before running a guess sequence against any account:

- **Find the threshold and the reset window** — how many failures before lockout, and how long (or what event) clears the counter. Where this isn't stated in the scope, it's unknown, and the default is to assume a tight one.
- **Prefer a small, high-confidence list** over an exhaustive one against a live login; this is what pushes most engagements toward [password spraying](password_spraying.md) or [hash cracking](hash_cracking.md) offline instead of a true one-account, many-password brute force online.
- **Watch for a real user getting locked out as a side effect**, and know the escalation/halt path for it under the engagement's rules — see [work_within_scope](../../../skills/offensive_security/methodology/work_within_scope/SKILL.md).

## Where lockout isn't the limit

Offline password cracking against a captured hash has no login endpoint to lock, which is why ATT&CK keeps it as its own sub-technique, [Password Cracking](hash_cracking.md), rather than folding it into guessing: the constraint there is compute, not an account counter.

## References

[^t1110-001]: MITRE ATT&CK, *Brute Force: Password Guessing*, Sub-technique T1110.001, Enterprise. https://attack.mitre.org/techniques/T1110/001/ (accessed 2026-12-12).
[^brute-src]: `3ndG4me`, *Offensive Security Programming*, `Auth_Attacks/SMB/smb_brute.py` and `Auth_Attacks/Web_Login/login_attack_brute.py`, GitHub. https://github.com/3ndG4me/Offensive-Security-Programming/blob/master/Auth_Attacks/SMB/smb_brute.py (accessed 2026-12-12).
[^auth-cs]: OWASP Cheat Sheet Series Team, *Authentication Cheat Sheet*, sections Account Lockout and Multi-Factor Authentication. https://cheatsheetseries.owasp.org/cheatsheets/Authentication_Cheat_Sheet.html (accessed 2026-12-12).
[^t1110-001-mit]: MITRE ATT&CK, *Brute Force: Password Guessing*, Sub-technique T1110.001, Enterprise, Mitigations: Account Use Policies (M1032). https://attack.mitre.org/techniques/T1110/001/ (accessed 2026-12-12).
