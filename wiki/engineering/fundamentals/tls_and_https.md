---
title: TLS and HTTPS
summary: "What TLS actually provides — a secure channel with authentication, confidentiality and integrity — how the 1.3 handshake sets it up, what certificates and the chain of trust do, and the operational facts (verify certs, keep keys safe, don't roll your own)."
sensitivity: public
skills: []
external: []
last_verified: 2026-12-11
---

# TLS and HTTPS

> **In short:** TLS is the layer that turns a raw TCP connection into a secure channel. RFC 8446 (TLS 1.3) states its goal directly: "to provide a secure channel between two communicating peers", giving authentication (you're talking to who you think), confidentiality (eavesdroppers see only ciphertext) and integrity (tampering is detected). HTTPS is simply HTTP over that channel. The engineering rules are short: use TLS 1.3, always verify certificates, protect private keys, and never implement the protocol or its crypto yourself.

Every time a client connects to a server over the public internet, TLS is what stops a network observer from reading or altering the traffic. HTTPS is HTTP running inside a TLS connection; the same TLS protects SMTP, database connections and more.

## What a secure channel means

"The primary goal of TLS is to provide a secure channel between two communicating peers; the only requirement from the underlying transport is a reliable, in-order data stream".[^goal] That channel provides, per the spec:

- **Authentication.** "The server side of the channel is always authenticated";[^auth] the client optionally. This is what a certificate establishes — that you are really talking to `example.com` and not an impostor.
- **Confidentiality.** "Data sent over the channel after establishment is only visible to the endpoints."[^conf] An observer sees ciphertext (though TLS "does not hide the length" of what's sent).[^conf]
- **Integrity.** Data cannot be modified in flight without detection.[^integrity]

TLS sits on top of TCP (the "reliable, in-order data stream" it requires) and below the application protocol, which is why HTTP, once inside TLS, needs no changes.

## The handshake

Before any application data flows, the peers run the **TLS handshake**, which produces "[t]he cryptographic parameters used by the secure channel".[^overview] In it they agree on a protocol version and cipher, the server presents its certificate and proves it holds the matching private key, and the two derive shared session keys (via an ephemeral Diffie-Hellman exchange, which gives *forward secrecy* — recording the traffic and later stealing the server key still won't decrypt past sessions). TLS 1.3 streamlined this to one round trip, so HTTPS connections set up faster than under 1.2.

## Certificates and the chain of trust

A certificate binds a public key to an identity (a domain) and is signed by a Certificate Authority (CA). Your system trusts a set of root CAs; a server's certificate is trusted if it chains up to one of them, is unexpired, and matches the hostname. This is the whole basis of server authentication — so **certificate verification is not optional.** Disabling it (the infamous `InsecureSkipVerify` / `verify=False`) removes authentication entirely and silently invites a man-in-the-middle; never do it outside a controlled test.

## Operational rules

- **Use TLS 1.3** (or 1.2 at the oldest). Older versions (SSL, TLS 1.0/1.1) are broken and deprecated.
- **Always verify certificates** — chain, expiry and hostname. Don't disable verification to "make it work".
- **Protect private keys** like any other secret: never in the repo, tight file permissions, rotate on exposure (see [secrets management](../secure_coding/secrets_management.md)).
- **Automate renewal.** Certificates expire; an expired cert is a self-inflicted outage. ACME/Let's Encrypt-style automation is standard (see [reverse proxies and TLS certificates](../infrastructure/reverse_proxies_and_tls_certificates.md)).
- **Never roll your own TLS or crypto.** Use the platform's library. The protocol's security lives in details that are easy to get wrong; see [applied cryptography](../secure_coding/applied_cryptography.md).

The attacker's-eye view of TLS and certificate failures belongs to the security domain; this page is about using it correctly.

## Footnotes

[^goal]: E. Rescorla, *The Transport Layer Security (TLS) Protocol Version 1.3*, RFC 8446, §1 Introduction, 2018. https://www.rfc-editor.org/rfc/rfc8446 (accessed 2026-12-11).
[^auth]: *The Transport Layer Security (TLS) Protocol Version 1.3*, RFC 8446, §1 (Authentication). https://www.rfc-editor.org/rfc/rfc8446 (accessed 2026-12-11).
[^conf]: *TLS 1.3*, RFC 8446, §1 (Confidentiality). https://www.rfc-editor.org/rfc/rfc8446 (accessed 2026-12-11).
[^integrity]: *TLS 1.3*, RFC 8446, §1 (Integrity). https://www.rfc-editor.org/rfc/rfc8446 (accessed 2026-12-11).
[^overview]: *TLS 1.3*, RFC 8446, §2 Protocol Overview. https://www.rfc-editor.org/rfc/rfc8446 (accessed 2026-12-11).
