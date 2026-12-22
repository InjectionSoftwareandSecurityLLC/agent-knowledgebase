---
title: "Password Spraying"
summary: "Why spraying tries one password against many accounts instead of many passwords against one, how lockout policy shapes the pace, and the maintainer's spray_wrapper for scripting the delay a spray tool itself doesn't manage."
sensitivity: public
skills:
  - ../../../skills/offensive_security/credentials/password_spray/SKILL.md
external: []
last_verified: "2026-12-12"
---

# Password Spraying

> **In short:** Password spraying tries one password, or a small set of commonly used ones, across many accounts, rather than many passwords against one account. The point of the loop order is to stay under each account's failed-login counter while still testing a large user population. The pace that keeps it there is the whole method — get it wrong and the spray becomes a self-inflicted denial of service.

ATT&CK's definition is explicit about the mechanism and the reason: "Password spraying uses one password (e.g. 'Password01'), or a small list of commonly used passwords, that may match the complexity policy of the domain. Logins are attempted with that password against many different accounts on a network to avoid account lockouts that would normally occur when brute forcing a single account with many passwords."[^t1110-003] Commonly targeted services include externally facing authentication endpoints that process logins at volume: cloud identity (Azure AD/Entra, Okta), VPN, webmail, and single sign-on portals.[^t1110-003]

## Why the loop order is the whole technique

[Brute forcing](brute_forcing.md) and spraying run the same two loops — over accounts and over passwords — in opposite order:

- **Brute force:** one account, many passwords. Every failure counts against that one account's lockout threshold.
- **Spray:** one password (or a few), many accounts. No single account accumulates enough failures to lock, because each only sees one or two attempts per sweep.

The maintainer's own `Password_Spray_SMB` and `Password_Spray_Web` scripts in *Offensive Security Programming* show this concretely: in `smb_spray.py`, the outer loop is over the password file and the inner loop is over the user file, so every user gets tried against the current password before the script even moves to the next one[^spraywrapper-note] — the opposite nesting from the `SMB`/`Web_Login` brute-force scripts in the same repository, where a single user is held fixed while every password in the list is tried against it.[^smb-brute]

## Pacing: the part a login endpoint doesn't do for you

Spraying only avoids lockout if the sweep respects the target's lockout window — a counter that resets after some period, or a fixed threshold per account. A loop with no delay at all just lands every account's lockout counter near its limit at once; the SMB and web spray scripts above add a counter and a `time.sleep()` after a configurable number of attempts for exactly this reason.[^spray-smb-src] [Brute forcing's lockout and rate-limit discussion](brute_forcing.md#account-lockout-and-rate-limit-awareness) applies here too — spraying doesn't eliminate the lockout risk, it spreads it thin enough that a reasonable policy doesn't trip it, which means the actual threshold and reset window have to be known or estimated before the pace is chosen.

Most general-purpose spray and login-brute tools (`trevorspray`, `crackmapexec`, and similar) weren't written with that pacing built in. `3ndG4me`'s [`spray_wrapper`](https://github.com/3ndG4me/spray_wrapper) exists to add it on top of them rather than reimplement each tool: "This is just a simple modular wrapper to help cleanly integrate a proper delay and iteration cycle over common password spraying tools that don't support it."[^spray-wrapper-readme] It currently names `trevorspray` and `crackmapexec` as supported tools.[^spray-wrapper-readme] It takes the target, a password file, a username/email file, and the tool to drive, and "You can then specify a delay amount in seconds and how many passwords to try within that delay."[^spray-wrapper-readme] Its module system is deliberately extensible: "You can create new modules by adding them to the modules folder."[^spray-wrapper-readme] Each module is a function that receives the run's data; it's wired into the main program with a small dispatch check.[^spray-wrapper-readme]

<!-- check: skip: illustrative, needs a live spray tool and target endpoint -->
```text
python3 spray_wrapper.py -u https://login.windows.net/<tenant>/oauth2/token \
  -p passwords.txt -e emails.txt -t trevorspray -a 3 -d 500 -x http://127.0.0.1:8080
```

That example from the project's own README tries 3 passwords every 500 seconds against the given OAuth token endpoint, proxied through a local listener.[^spray-wrapper-readme]

## Password lists for spraying

A spray's password list is deliberately small and high-confidence, not exhaustive — the whole point is to stay under a handful of attempts per account. [`spraygen`](https://github.com/3ndG4me/spraygen) is built for generating exactly that kind of targeted, low-volume list (seasons, years, sports teams, common patterns) rather than a general cracking dictionary; see [wordlists and rules](wordlists_and_rules.md).

## References

[^t1110-003]: MITRE ATT&CK, *Brute Force: Password Spraying*, Sub-technique T1110.003, Enterprise. https://attack.mitre.org/techniques/T1110/003/ (accessed 2026-12-12).
[^spraywrapper-note]: `3ndG4me`, *Offensive Security Programming*, `Auth_Attacks/Password_Spray_SMB/smb_spray.py` and `Auth_Attacks/Password_Spray_Web/login_attack_spray.py`, GitHub. https://github.com/3ndG4me/Offensive-Security-Programming/blob/master/Auth_Attacks/Password_Spray_SMB/smb_spray.py (accessed 2026-12-12).
[^smb-brute]: `3ndG4me`, *Offensive Security Programming*, `Auth_Attacks/SMB/smb_brute.py`, GitHub. https://github.com/3ndG4me/Offensive-Security-Programming/blob/master/Auth_Attacks/SMB/smb_brute.py (accessed 2026-12-12).
[^spray-smb-src]: `3ndG4me`, *Offensive Security Programming*, `Auth_Attacks/Password_Spray_SMB/smb_spray.py`, GitHub (the `attempts`/`delay` counter and `time.sleep` call). https://github.com/3ndG4me/Offensive-Security-Programming/blob/master/Auth_Attacks/Password_Spray_SMB/smb_spray.py (accessed 2026-12-12).
[^spray-wrapper-readme]: `3ndG4me`, *spray_wrapper*, README, GitHub. https://github.com/3ndG4me/spray_wrapper (accessed 2026-12-12).
