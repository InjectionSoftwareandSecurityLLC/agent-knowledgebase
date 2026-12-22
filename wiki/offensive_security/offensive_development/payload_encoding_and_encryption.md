---
title: "Payload Encoding and Encryption"
summary: "Why red-team payloads and tool data are encoded or encrypted, what each protects against, what ATT&CK says defenders should look for, and the key-handling decisions. Concept only."
sensitivity: public
skills:
  - ../../../skills/offensive_security/offensive_development/encrypt_payload_data/SKILL.md
external:
  - path: ../../engineering/secure_coding/applied_cryptography.md
    by: author
    summary: How to use cryptography correctly, which this page deliberately does not repeat.
last_verified: "2026-12-12"
---

# Payload Encoding and Encryption

> **In short:** Encoding changes how data looks; encryption makes it unreadable without a key. Offensive tooling uses both to keep content out of static inspection and out of casual reading in transit or at rest. Neither makes a tool invisible: defenders detect the decoding step, the entropy, and the behaviour that follows. Treat the key as the real design problem.

## What the techniques are

ATT&CK groups this under *Obfuscated Files or Information* (T1027): "Adversaries may attempt to make an executable or file difficult to discover or analyze by encrypting, encoding, or otherwise obfuscating its contents on the system or in transit."[^t1027] It also notes that "Payloads may be compressed, archived, or encrypted in order to avoid detection."[^t1027] The sub-technique *Encrypted/Encoded File* (T1027.013) adds the limit that matters most: encryption can cause "a lapse in detection of static signatures, only for this malicious content to be revealed (i.e., Deobfuscate/Decode Files or Information) at the time of execution/use."[^t1027013]

## Why a red team does it

- **Static signatures.** A known tool's bytes match a signature; transformed bytes do not, until the content is revealed in memory.
- **Data at rest and in transit.** Collected data and tasking should not be readable by anyone who finds the file or captures the traffic. This is also a client-data obligation, not only a stealth one.
- **Operator safety.** Encrypting what a tool holds limits harm if a tool or its output is found.

## Encoding is not encryption

Base64-style encoding and simple byte transformations have no secret: anyone who knows the scheme reverses them. They change appearance, nothing more. Real encryption needs a vetted algorithm and proper key management, and the [applied cryptography](../../engineering/secure_coding/applied_cryptography.md) article is the reference for using it correctly. Home-made ciphers are a defect, in a red team's tool as much as in a client's application.

## The key is the design problem

| Question | Why it matters |
|---|---|
| Where does the key live? | A key stored beside the data defeats the point; a key fetched at run time adds a network step defenders can see |
| Who can derive it? | Keys tied to the target environment mean a captured sample cannot be opened elsewhere |
| How is it rotated per engagement? | Reusing one key across clients links the engagements and leaks if one is burned |
| What happens on failure? | A tool should fail closed and quietly, not crash or print |

## What defenders look for

ATT&CK's detection analytics for T1027 are behavioural. They include scripts or odd parent processes that create encoded, compressed or encrypted files, "Detects use of gzip, base64, tar, or openssl in scripts or commands that encode/encrypt files after file staging or system enumeration." and "Identifies transfer of base64, uuencoded, or high-entropy files over HTTP, FTP, or custom protocols in lateral movement or exfiltration streams."[^t1027] So entropy measurement, archive-tool use, and the decode-then-execute sequence are the visible parts. Plan for them: a payload that decrypts straight into running code produces a detectable moment, and the test may be exactly whether the client's tools catch it.

## Course topic

`3ndG4me`'s *Offensive Security Programming* has an "Encrypting Data" topic in its binary toolkits, used to teach file encryption and decryption as the basis for protecting tool data.[^tree] Its ransomware exercise reuses the idea under strict safety limits; see [emulation tooling](emulation_tooling.md).

## References

[^t1027]: MITRE ATT&CK, *Obfuscated Files or Information*, Technique T1027, Enterprise. https://attack.mitre.org/techniques/T1027/ (accessed 2026-12-12).
[^t1027013]: MITRE ATT&CK, *Obfuscated Files or Information: Encrypted/Encoded File*, Sub-technique T1027.013, Enterprise. https://attack.mitre.org/techniques/T1027/013/ (accessed 2026-12-12).
[^tree]: `3ndG4me`, *Offensive Security Programming*, `Binary_Toolkits` directory listing (folder names only), GitHub. https://github.com/3ndG4me/Offensive-Security-Programming/tree/main/Binary_Toolkits (accessed 2026-12-12).
