---
title: Phishing-Resistant Authentication and Admin Accounts
summary: "Why passkeys and hardware security keys beat codes and push prompts, what NIST SP 800-63B-4 and CISA say about it, and how to protect and recover the few accounts (email, registrar, GitHub, cloud root, payments, password manager) that can take over everything."
sensitivity: public
skills:
  - ../../../skills/defensive_security/identity_and_access/secure_admin_accounts/SKILL.md
external:
  - path: ../../engineering/secure_coding/password_storage_and_login.md
    by: author
    summary: >
      How to store passwords and build a login for your own application; this
      article is about the accounts you hold at other providers.
  - path: ../../engineering/backend/sessions_tokens_and_oauth.md
    by: author
    summary: >
      Sessions, tokens and OAuth for your product's users.
last_verified: 2026-12-19
---

# Phishing-Resistant Authentication and Admin Accounts

> **In short:** A code typed into a fake login page works for the attacker too. Passkeys and hardware security keys do not, because they only answer the real site. Put them on the handful of accounts that can take over everything else, register more than one, and write down how you would get back in.

Most account takeovers do not break cryptography; they ask the user for the password and the code. CISA's fact sheet describes the standard attack: a message sends the user to a site that mimics the company's login portal, and the user submits their username, password and the six-digit code from their authenticator app.[^cisa] A second factor that a person can be talked into typing is not enough for the accounts that matter most. This article is about those accounts: yours, your co-founder's, and the ones you hold at providers. Authentication for your product's own users is covered in [password storage and login](../../engineering/secure_coding/password_storage_and_login.md).

## What phishing resistance means

NIST SP 800-63B-4 defines it as "the ability of the authentication protocol to prevent the disclosure of authentication secrets and valid authenticator outputs to an impostor verifier (i.e., an attacker fraudulently posing as the verifier) without relying on the vigilance of the claimant."[^nist] The definition adds that it does not matter how the user reached the impostor, whether through search engine optimization or an email. The point is that the protection must not depend on the user spotting the fake.

SP 800-63B-4 is final: NIST's page lists it as published in July 2025, with the final version dated 07/31/25, after drafts in December 2022 and August 2024, and says it supersedes SP 800-63B.[^nist-csrc] Its key requirements:

- Verifiers "SHALL offer at least one phishing-resistant authentication option at AAL2", and federal agencies must require their staff, contractors and partners to use phishing-resistant authentication; everyone else's verifiers "SHOULD encourage" it whenever practical.[^nist]
- AAL3, the highest level, requires a cryptographic authenticator with a non-exportable private key that provides phishing resistance.[^nist]
- Look-up secrets, including one-time recovery codes, "are not phishing-resistant."[^nist]

These are requirements for government verifiers, not for your account at a provider; they are useful as a statement of what current practice treats as strong.

## The ladder of second factors

CISA ranks MFA forms from strongest to weakest.[^cisa]

| Form | CISA's assessment |
|---|---|
| FIDO/WebAuthn (passkeys, security keys) or PKI-based | Phishing-resistant; push bombing, SS7 and SIM swap attacks are not applicable. The "gold standard" |
| App-based one-time codes, or push with number matching | Vulnerable to phishing; resistant to push bombing. The best option for small and medium businesses that cannot yet implement phishing-resistant MFA |
| Push notification without number matching | Vulnerable to push bombing and user error |
| SMS or voice code | Vulnerable to phishing, SS7 and SIM swap; "only be used as a last resort" |

CISA adds that any form of MFA is better than none, and that organizations unable to use phishing-resistant MFA yet should add controls such as number matching.[^cisa] It "strongly urges system administrators and other high-value targets" to implement or plan their migration to phishing-resistant MFA, and the founder of a small SaaS holds exactly the access an attacker wants.[^cisa] CISA's description of FIDO2 notes the authenticator can be a separate physical token (a roaming authenticator, over USB or NFC) or built into a laptop or phone (a platform authenticator).[^cisa]

## Passkeys, security keys and sync

The FIDO Alliance describes passkeys as FIDO credentials that replace passwords with cryptographic key pairs, used from computers, phones or security keys. A passkey can be synced securely across a user's devices, or bound to a particular device; those that sync through a cloud service are "synced passkeys", and those that never leave one device, including those on FIDO security keys, are "device-bound passkeys".[^fido]

Services are building on this. GitHub says passkeys let you sign in without a password and without a separate two-factor step; if you use 2FA, a passkey satisfies both requirements.[^gh-passkey] AWS recommends phishing-resistant MFA such as passkeys and security keys wherever possible,[^iam] Stripe recommends passkeys or hardware security keys for its Dashboard because they are resistant to phishing and says SMS MFA is vulnerable to SIM-swapping and interception, so use it only as a last resort,[^stripe] and Google's Advanced Protection Program requires signing in with a passkey or security key.[^google]

### Perspectives

**Synced passkeys or hardware keys for the top accounts?** The sources give different weights to the same trade-off.

- *NIST SP 800-63B-4*, Appendix B: "Authentication at AAL2 may be supported subject to the above requirements. However, syncing violates the non-exportability requirements of AAL3." The appendix sets requirements for keys held in a sync fabric, including that access to them is protected by AAL2-equivalent MFA, and notes that a Backup Eligible flag distinguishes device-bound authenticators from those that may be cloned to more than one device.[^nist]
- *The FIDO Alliance* describes passkeys as securely syncable across a user's devices, or device-bound; security keys hold device-bound passkeys, which never leave a single device.[^fido]

For a small team the practical reading is: synced passkeys are a large step up from codes for ordinary accounts, and a separate hardware security key adds a factor that no cloud account can leak, so the cloud root user, the registrar and the password manager are where to spend one. That reading is this article's, not a quotation from either source.

### And codes still have a role

GitHub's own advice, as of this check, is to configure 2FA with a time-based one-time password (TOTP) app, with security keys as backup methods, in preference to SMS.[^gh-2fa] That is below CISA's top tier, because TOTP codes can be phished. Use it where a service offers nothing better, and where it does offer passkeys or security keys, move up the ladder. Whatever method you use, do not leave SMS as the only or a fallback factor on high-value accounts: CISA says it should be a last resort,[^cisa] and attackers try to force authentication through weaker flows, so OWASP warns to prevent fallback from phishing-resistant authenticators to lower-assurance methods unless a documented policy requires it.[^owasp-mfa]

## The accounts that can take over everything

A short list of accounts controls the rest. An attacker who holds one of them can reset passwords elsewhere, redirect your domain, push code or move money.

| Account | Why it matters | What to do |
|---|---|---|
| Email (the address used for resets and recovery) | Every "forgot password" mail goes here | Phishing-resistant MFA; consider Google's Advanced Protection if on Google; no mail forwarding rules you did not create; a dedicated address for admin accounts |
| Domain registrar and DNS | Control of DNS redirects web and mail traffic and lets an attacker get valid certificates for your domain | MFA on every account that can change DNS; a registrar that offers MFA (CISA's advice is to move if it does not); alerts on record changes; watch certificate transparency |
| GitHub (owners) | Code, secrets and deploy paths | Passkey or security key; two owners; recovery codes stored offline; require 2FA for the organization |
| Cloud root and break-glass admin | Everything in the account | See the root-user practices below |
| Payment provider | Money, customer data | Passkey or security key, a team with least-privilege roles, no shared logins |
| Password manager | Holds all other credentials | The strongest MFA; a recovery kit stored offline |
| Identity provider or SSO (if used) | Gate to everything behind it | As email |

CISA's directive on DNS tampering gives the case for the registrar row. Attackers compromise credentials for an account that can change DNS records, alter A, MX or NS records so traffic goes through infrastructure they control, and, because they control the records, can obtain valid certificates for the domain so that redirected traffic decrypts without browser warnings.[^cisa-dns] The directive's remedies included changing the passwords of every account that can change DNS records, adding MFA to all of them with a preference for phishing-resistant factors (SMS-based MFA is not recommended, citing NIST SP 800-63B), and monitoring certificate transparency logs for certificates you did not request.[^cisa-dns] It was written for federal agencies and is now closed; the attack path it describes is the same for a company domain.

### AWS root, as a worked case

AWS's root user guidance is specific enough to copy for other providers:[^root]

- Use the root user only for the tasks that require it, and create an administrative user for everyday work.
- Do not create access keys for the root user.
- All AWS account types require MFA on the root user; you can register up to eight MFA devices and AWS strongly recommends several, for resilience.
- Consider multi-person approval, so no one person can access both the password and the MFA.
- Use a group email address managed by the business for root credentials, not used for anything else.
- Restrict access to the account recovery mechanisms: the root email inbox and the registered phone number. AWS says no one person should have access to both, because both are verification channels for recovering the root password.
- Monitor root sign-ins and usage.

For a solo founder two groups of people are not available. The solo-sized version is: a hardware key kept in a safe place as one MFA device, a second registered device elsewhere, the recovery email under its own strong MFA, and a sealed written record of how to recover, held by someone you trust or in a safe.

## Recovery and break-glass

Strong authentication creates a new risk: you can lock yourself out. NIST asks verifiers to encourage subscribers to keep at least two separate means of authentication, to minimize the need for account recovery, and it requires that an account recovery event always sends notifications to help detect fraudulent recovery.[^nist] GitHub says the same in practical terms: configure two or more authentication methods, and set up recovery methods; the recovery codes file holds one-time codes for when you cannot reach your 2FA method, and you should download it and store the codes securely.[^gh-recovery] For GitHub organizations, if there is only one owner the organization's projects can become inaccessible when that owner is unreachable, so GitHub recommends at least two people hold the owner role.[^gh-owner]

A break-glass plan is the written answer to *everything is locked, what now*. For each crown-jewel account, record where the second authenticator is kept, where the recovery codes are, who can reach the recovery email and phone, how long recovery takes, and who must be told when a recovery happens. Store the record offline, not in the password manager it may be needed to unlock. Test one recovery a year. AWS puts the same warning for the root password: do not store it with tools that depend on AWS services in an account accessed with that same password.[^root] Using the break-glass path is a security event: alert on it, and rotate afterwards ([account compromise response](../incident_response/README.md)).

## Passwords still exist

Where a password remains, NIST's rules are short: allow password managers and autofill, do not impose composition rules or periodic changes (but force a change on evidence of compromise), and do not use knowledge-based security questions.[^nist] The storage side is in [password storage and login](../../engineering/secure_coding/password_storage_and_login.md).

## Traps that really bite

- MFA on the main account, SMS or an old recovery email as the way around it.
- One security key and no spare, kept in the same bag as the laptop.
- Recovery codes in the same password manager they would unlock.
- The domain registrar account on a personal email with no MFA, three years after it was created.
- A shared login to the payment dashboard or the cloud root.
- Approving a push prompt nobody sent.

## Further reading

- CISA, *Implementing Phishing-Resistant MFA*: a short fact sheet with the ladder above.
- NIST, *SP 800-63B-4*: sections on phishing resistance, authenticator types, account recovery and Appendix B on syncable authenticators.
- AWS, *Root user best practices for your AWS account*: the model for protecting a break-glass account.
- GitHub, *Configuring two-factor authentication recovery methods*.

## References

[^cisa]: Cybersecurity and Infrastructure Security Agency, *Implementing Phishing-Resistant MFA*, October 2022. https://www.cisa.gov/sites/default/files/publications/fact-sheet-implementing-phishing-resistant-mfa-508c.pdf (accessed 2026-12-19).
[^nist]: Temoshok, D., et al., *Digital Identity Guidelines: Authentication and Authenticator Management*, NIST Special Publication 800-63B-4, July 2025. https://pages.nist.gov/800-63-4/sp800-63b.html (accessed 2026-12-19).
[^nist-csrc]: NIST Computer Security Resource Center, *SP 800-63B-4, Digital Identity Guidelines: Authentication and Authenticator Management*. https://csrc.nist.gov/pubs/sp/800/63/b/4/final (accessed 2026-12-19).
[^fido]: FIDO Alliance, *Passkeys*. https://fidoalliance.org/passkeys/ (accessed 2026-12-19).
[^gh-passkey]: GitHub, *About passkeys*, GitHub Docs. https://docs.github.com/en/authentication/authenticating-with-a-passkey/about-passkeys (accessed 2026-12-19).
[^gh-2fa]: GitHub, *Configuring two-factor authentication*, GitHub Docs. https://docs.github.com/en/authentication/securing-your-account-with-two-factor-authentication-2fa/configuring-two-factor-authentication (accessed 2026-12-19).
[^gh-recovery]: GitHub, *Configuring two-factor authentication recovery methods*, GitHub Docs. https://docs.github.com/en/authentication/securing-your-account-with-two-factor-authentication-2fa/configuring-two-factor-authentication-recovery-methods (accessed 2026-12-19).
[^gh-owner]: GitHub, *Maintaining ownership continuity for your organization*, GitHub Docs. https://docs.github.com/en/organizations/managing-peoples-access-to-your-organization-with-roles/maintaining-ownership-continuity-for-your-organization (accessed 2026-12-19).
[^iam]: Amazon Web Services, *Security best practices in IAM*, AWS Identity and Access Management User Guide. https://docs.aws.amazon.com/IAM/latest/UserGuide/best-practices.html (accessed 2026-12-19).
[^root]: Amazon Web Services, *Root user best practices for your AWS account*, AWS Identity and Access Management User Guide. https://docs.aws.amazon.com/IAM/latest/UserGuide/root-user-best-practices.html (accessed 2026-12-19).
[^stripe]: Stripe, *Security at Stripe*, Stripe Documentation. https://docs.stripe.com/security (accessed 2026-12-19).
[^google]: Google, *Common questions with Advanced Protection Program*, Google Account Help. https://support.google.com/accounts/answer/7539956 (accessed 2026-12-19).
[^cisa-dns]: Cybersecurity and Infrastructure Security Agency, *ED 19-01: Mitigate DNS Infrastructure Tampering*. https://www.cisa.gov/news-events/directives/ed-19-01-mitigate-dns-infrastructure-tampering (accessed 2026-12-19).
[^owasp-mfa]: OWASP Cheat Sheet Series Team, *Multifactor Authentication Cheat Sheet*. https://cheatsheetseries.owasp.org/cheatsheets/Multifactor_Authentication_Cheat_Sheet.html (accessed 2026-12-19).
