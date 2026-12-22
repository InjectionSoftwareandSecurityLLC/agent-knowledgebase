---
title: "Credential Stuffing"
summary: "Replaying real username/password pairs from an unrelated breach against a target service, why it works on password reuse rather than weak passwords, and the controls it has to get past."
sensitivity: public
skills: []
external: []
last_verified: "2026-12-12"
---

# Credential Stuffing

> **In short:** Credential stuffing replays username/password *pairs* taken from a breach of one service against a different, unrelated service, betting on password (and username) reuse rather than on guessing anything. It is tested, not simulated with invented pairs, because the entire premise is that the pairs are real and already correct somewhere.

ATT&CK separates this from the other three Brute Force sub-techniques because nothing is guessed: "Adversaries may use credentials obtained from breach dumps of unrelated accounts to gain access to target accounts through credential overlap. Occasionally, large numbers of username and password pairs are dumped online when a website or service is compromised and the user account credentials accessed. The information may be useful to an adversary attempting to compromise accounts by taking advantage of the tendency for users to use the same passwords across personal and business accounts."[^t1110-004] Like guessing, it carries its own lockout risk: "Credential stuffing is a risky option because it could cause numerous authentication failures and account lockouts, depending on the organization's login failure policies."[^t1110-004]

## Why it works independent of password strength

A perfectly strong, unguessable password does nothing against stuffing if it was reused on a service that was later breached — the attack doesn't care how the password was chosen, only whether it appears somewhere else too. OWASP's Credential Stuffing Prevention Cheat Sheet ties the attack as much to username reuse as password reuse: "Credential stuffing attacks rely on not just the re-use of passwords between multiple sites, but also the re-use of usernames. A significant number of websites use the email address as the username, and as most users will have a single email address they use for all their accounts, this makes the combination of an email address and password very effective for credential stuffing attacks."[^owasp-cs] Its own suggested defense follows directly from that: "Requiring users to create their own username when registering on the website makes it harder for an attacker to obtain valid username and password pairs for credential stuffing, as many of the available credential lists only include email addresses."[^owasp-cs]

## Testing it on an authorized engagement

Simulating credential stuffing for a client means testing **against the pairing behavior**, not reproducing a real breach dump:

- The engagement never supplies, downloads or stores a real breach corpus. Real breach data is explicitly out of scope for this knowledgebase and for an authorized test that wants to stay defensible — see [sensitivity](../../../core/conventions/sensitivity.md) and [wordlists and rules](wordlists_and_rules.md) for what's generated and used instead.
- A realistic stand-in is a client-supplied or synthetic set of username/password pairs (e.g. the client's own password-reuse audit data, or deliberately planted test accounts), used strictly within the engagement's scope.
- Because the check is on *pairing behavior* and lockout handling, not on cracking anything, it's closer in mechanics to [password spraying](password_spraying.md) than to guessing — many accounts, each tried with its own specific candidate rather than a shared one — and the same pacing and lockout-awareness considerations in [brute forcing](brute_forcing.md#account-lockout-and-rate-limit-awareness) apply.

## Automated detection a target may already have

Because the attack is automated and high-volume by nature, ATT&CK's own detection guidance for this sub-technique watches for the pattern rather than any single failed login: a burst of failed authentications with rotating usernames against a login or remote-management service using reused, previously-breached username/password combinations, and the same source IP performing multiple authentication attempts using known breached combinations across different identities in an identity provider.[^t1110-004-det] A credential-stuffing test against a target with that kind of detection in place should expect to be caught — and reporting whether it was caught, not just whether a pair worked, is part of the finding.

## References

[^t1110-004]: MITRE ATT&CK, *Brute Force: Credential Stuffing*, Sub-technique T1110.004, Enterprise. https://attack.mitre.org/techniques/T1110/004/ (accessed 2026-12-12).
[^owasp-cs]: OWASP Cheat Sheet Series Team, *Credential Stuffing Prevention Cheat Sheet*, section Require Unpredictable Usernames. https://cheatsheetseries.owasp.org/cheatsheets/Credential_Stuffing_Prevention_Cheat_Sheet.html (accessed 2026-12-12).
[^t1110-004-det]: MITRE ATT&CK, *Brute Force: Credential Stuffing*, Sub-technique T1110.004, Enterprise, Detection (AN1264, AN1265). https://attack.mitre.org/techniques/T1110/004/ (accessed 2026-12-12).
