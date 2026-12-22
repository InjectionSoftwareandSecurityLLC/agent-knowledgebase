---
title: Malicious Documents
summary: How a document becomes a payload — macros, template injection, and exploiting the reader application itself — and why document types survive mail filtering better than executables.
sensitivity: public
skills:
  - ../../../skills/offensive_security/initial_access/deliver_payload/SKILL.md
external: []
last_verified: 2026-12-12
---

# Malicious Documents

> **In short:** A malicious document gets its payload to run one of three ways: a macro or script the document itself carries and the user is talked into enabling, a reference the document's file format resolves at open time (template injection), or a vulnerability in the reader application that the document's content triggers without needing the user to approve anything. All three follow from User Execution, and the second two can run without the user clicking past a security prompt at all.

Documents are a favoured attachment payload (see [phishing_payloads_and_delivery](phishing_payloads_and_delivery.md)) precisely because `.doc`, `.pdf`, `.xls` and similar extensions are rarely blocked outright by a mail gateway the way an executable is.[^t1204-002] ATT&CK's User Execution: Malicious File sub-technique lists the file types adversaries rely on this way: ".doc, .pdf, .xls, .rtf, .scr, .exe, .lnk, .pif, .cpl, .reg, and .iso."[^t1204-002]

## Macro and script payloads

The most common mechanism: an Office document carries a VBA macro (or a similar script in another suite), and the content needs the user to click past a warning — "Enable Content," "Enable Editing" — to run.[^t1204-002] ATT&CK's own note on what makes this work: "Adversaries may employ various forms of Masquerading and Obfuscated Files or Information to increase the likelihood that a user will open and successfully execute a malicious file. These methods may include using a familiar naming convention and/or password protecting the file and supplying instructions to a user on how to open it."[^t1204-002] That password step is the same archive-password trick covered in [phishing_payloads_and_delivery](phishing_payloads_and_delivery.md#attachment-payloads), applied to the document container itself rather than a surrounding zip.

This path depends entirely on the user clicking past a prompt, which is also its weakness: a target who has been taught to distrust "Enable Content" defeats it regardless of how good the macro is.

## Template injection: no macro needed

Office's newer XML-based formats (`.docx`, `.xlsx`, `.pptx`) are "packed together ZIP archives compromised of various XML files, referred to as parts," and some of those parts "may reference shared public resources accessed via online URLs" — including a template file "fetched when the document is loaded."[^t1221] ATT&CK describes the abuse directly: "Adversaries may abuse these templates to initially conceal malicious code to be executed via user documents. Template references injected into a document may enable malicious payloads to be fetched and executed when the document is loaded."[^t1221] Because no macro, script or other typical indicator is present in the document itself until the remote template is fetched, this evades the static scans that look for embedded macros.[^t1221] The same technique works against the older `.rtf` format by altering a `*\template` control word to point at a malicious resource, and the fetch itself can be aimed at an SMB or HTTPS URL purely to capture the authentication attempt the fetch triggers (Forced Authentication), independent of whether any payload ever runs.[^t1221]

## Exploiting the reader application

The third path skips persuasion entirely: a vulnerability in the application that opens the document — Office itself, Adobe Reader, or another common reader — is triggered by the document's content and runs code without the user approving anything beyond opening the file. ATT&CK's Exploitation for Client Execution groups this with browser-based exploitation and third-party application exploitation under one idea: "Users will expect to see files related to the applications they commonly used to do work, so they are a useful target for exploit research and development because of their high utility."[^t1203] Of the three, this path requires the most up-front work (a working exploit for a specific reader version) and is the only one with no user-visible warning to defeat — see [exploiting_external_services](exploiting_external_services.md) and the *exploitation* subdomain for how an exploit like this gets built and weaponized in the first place.

## Choosing between them

| Path | User action needed | Static detection | Up-front cost |
|---|---|---|---|
| Macro / script | Click past a security prompt | Macro content is a known detection signature | Low |
| Template injection | Open the file only | Nothing suspicious until the fetch happens[^t1221] | Low–medium |
| Reader exploitation | Open the file only | Depends entirely on the exploit, not the document | High (needs a working exploit) |

## Handoff

Whichever path runs, the result is the same as any other successful attachment payload: code executing on the target's machine, which is [payload_handoff_to_c2](payload_handoff_to_c2.md).

## References

[^t1204-002]: MITRE ATT&CK, *User Execution: Malicious File*, Sub-technique T1204.002, Enterprise. https://attack.mitre.org/techniques/T1204/002/ (accessed 2026-12-12).
[^t1221]: MITRE ATT&CK, *Template Injection*, Technique T1221, Enterprise. https://attack.mitre.org/techniques/T1221/ (accessed 2026-12-12).
[^t1203]: MITRE ATT&CK, *Exploitation for Client Execution*, Technique T1203, Enterprise. https://attack.mitre.org/techniques/T1203/ (accessed 2026-12-12).
