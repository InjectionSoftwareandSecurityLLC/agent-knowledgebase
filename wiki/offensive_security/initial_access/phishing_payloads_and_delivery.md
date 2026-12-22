---
title: Phishing Payloads and Delivery
summary: The technical side of a phishing campaign's payload — attachment types, extension and icon spoofing, archive-password evasion, and the landing page a link delivers to.
sensitivity: public
skills:
  - ../../../skills/offensive_security/initial_access/build_landing_page/SKILL.md
  - ../../../skills/offensive_security/initial_access/deliver_payload/SKILL.md
external:
  - path: ../social_engineering/phishing.md
    by: author
    summary: The campaign side of phishing — the pretext, the email, running it on a platform like gophish, and the indicators a target is meant to notice. This article covers what the email attaches or links to, not the email itself.
last_verified: 2026-12-12
---

# Phishing Payloads and Delivery

> **In short:** Phishing has two technical halves. [Social engineering](../social_engineering/phishing.md) covers the pretext and the campaign; this article covers what the message actually carries — the attachment itself, or the page a link resolves to — and the tricks used to get either one past a target's attention and their defenses.

MITRE ATT&CK splits phishing's payload by channel into spearphishing attachment and spearphishing link.[^t1566] Both still need a human to act (opening the file, clicking the link), which is why ATT&CK treats the follow-through as its own technique, User Execution.[^t1204]

## Attachment payloads

ATT&CK's attachment sub-technique lists the common container types: "Microsoft Office documents, executables, PDFs, or archived files."[^t1566-001] Which one to use is a design choice between a few traps:

- **The container must survive the mail path.** Executables and some archive types are commonly blocked or stripped at the gateway; Office documents and PDFs usually are not, which is part of why [malicious_documents](malicious_documents.md) covers that payload type on its own.
- **Extension and icon spoofing.** ATT&CK notes that adversaries "frequently manipulate file extensions and icons in order to make attached executables appear to be document files, or files exploiting one application appear to be a file for a different one."[^t1566-001]
- **Archive-password evasion.** The email "may also contain instructions on how to decrypt an attachment, such as a zip file password, in order to evade email boundary defenses."[^t1566-001] A password-protected archive can't be opened and scanned by a gateway that never sees the password, so the instructions themselves are part of the payload's delivery, not an afterthought.
- **The pretext does the persuading.** "The text of the spearphishing email usually tries to give a plausible reason why the file should be opened, and may explain how to bypass system protections in order to do so."[^t1566-001] That text is campaign work — see [lures and payload pretexts](../social_engineering/lures_and_payload_pretexts.md).

## Link payloads and landing pages

A link payload avoids attaching anything inspectable at all: ATT&CK's link sub-technique describes links "accompanied by social engineering text" that "require the user to actively click or copy and paste a URL into a browser, leveraging User Execution."[^t1566-002] What the link resolves to is a page under the operator's control — see [build_landing_page](../../../skills/offensive_security/initial_access/build_landing_page/SKILL.md) for building one, and [build_phishing_infrastructure](../../../skills/offensive_security/social_engineering/build_phishing_infrastructure/SKILL.md) for the credential-capture and session-hijack variants a social-engineering campaign needs on top of a plain page.

ATT&CK flags two tricks worth knowing at the URL level itself, independent of what the destination page does:

- **IDN homograph domains.** Lookalike domains built from Unicode characters that render as the real brand's name.[^t1566-002]
- **URL-schema abuse.** ATT&CK's own example, `hxxp://google.com@1157586937`: a browser treats everything before the `@` as userinfo and discards it, so the text looks like it's pointing at `google.com` while the host is actually the numeric address after the `@`.[^t1566-002]

## Handoff

A landing page that only logs a credential is the end of the initial-access work for that target — the credential becomes material for [valid_accounts_and_credential_access](valid_accounts_and_credential_access.md) or the *credentials* subdomain. A landing page or attachment that instead runs code on the target's machine is the start of [payload_handoff_to_c2](payload_handoff_to_c2.md).

## References

[^t1566]: MITRE ATT&CK, *Phishing*, Technique T1566, Enterprise. https://attack.mitre.org/techniques/T1566/ (accessed 2026-12-12).
[^t1204]: MITRE ATT&CK, *User Execution*, Technique T1204, Enterprise. https://attack.mitre.org/techniques/T1204/ (accessed 2026-12-12).
[^t1566-001]: MITRE ATT&CK, *Phishing: Spearphishing Attachment*, Sub-technique T1566.001, Enterprise. https://attack.mitre.org/techniques/T1566/001/ (accessed 2026-12-12).
[^t1566-002]: MITRE ATT&CK, *Phishing: Spearphishing Link*, Sub-technique T1566.002, Enterprise. https://attack.mitre.org/techniques/T1566/002/ (accessed 2026-12-12).
