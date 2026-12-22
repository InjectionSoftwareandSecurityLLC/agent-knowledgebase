---
title: Domain Fronting and CDNs
summary: "What domain fronting is at the TLS/HTTP layer, why a shared CDN makes it work, how providers moved to enforce against it after 2018, and how defenders detect the SNI/Host mismatch and use certificate transparency."
sensitivity: public
skills:
  - ../../../skills/offensive_security/c2_and_infrastructure/deploy_redirector/SKILL.md
external: []
last_verified: 2026-12-12
---

# Domain Fronting and CDNs

> **In short:** Domain fronting hides the real destination of HTTPS traffic by putting one name in the TLS handshake (the SNI) and a different name in the HTTP Host header. When both names live on the same CDN, the CDN unwraps TLS against the innocent fronting name and then routes internally to the hidden one. MITRE files it as Proxy: Domain Fronting (T1090.004). It was a powerful evasion because the outside world only ever saw a connection to a trusted domain — but from 2018 onward major CDNs moved to enforce that the fronted name and the served certificate match, which narrowed it. Defenders detect it by inspecting the SNI/Host mismatch where they can see inside TLS, and by watching certificate transparency logs.

Domain fronting exploits a gap between two layers of the HTTPS stack. The **SNI** (Server Name Indication) is sent in the clear during the TLS handshake so that a host serving many sites knows which certificate to present; RFC 6066 introduced it precisely because "TLS does not provide a mechanism for a client to tell a server the name of the server it is contacting."[^rfc6066] The **Host header** is sent *inside* the encrypted session and tells the server which site the request is actually for. Normally they agree. Domain fronting makes them disagree on purpose.

## How it works

ATT&CK's definition is exact: domain fronting takes advantage of "routing schemes in Content Delivery Networks (CDNs) and other services which host multiple domains to obfuscate the intended destination of HTTPS traffic," and "involves using different domain names in the SNI field of the TLS header and the Host field of the HTTP header. If both domains are served from the same CDN, then the CDN may route to the address specified in the HTTP header after unwrapping the TLS header."[^t1090df] A variation, "domainless" fronting, leaves the SNI blank.[^t1090df]

The effect for an operator is that a network observer, a proxy, or a TLS-layer block only sees a connection to the high-reputation fronting domain. The C2 destination is invisible unless someone can read the encrypted Host header. That is why domain fronting was, for a time, one of the most effective redirector techniques ([redirectors](redirectors.md)).

## The post-2018 CDN enforcement

The technique depended on CDNs being willing to route a request whose Host did not match the name the TLS connection was established for. Starting in 2018, major providers moved against exactly that. Amazon's CloudFront announcement defines the behavior — "Domain Fronting is when a non-standard client makes a TLS/SSL connection to a certain name, but then makes a HTTPS request for an unrelated name" — and states the enforcement: "we will be checking that the account that owns the certificate we serve for a particular connection always matches the account that owns the request we handle on that connection."[^cloudfront] The same notice is careful that fronting "can't be used to impersonate domains," because the fronting client is non-standard and working around checks ordinary clients make.[^cloudfront]

The accurate, citable statement is therefore narrow: **CloudFront announced in 2018 that it would enforce a match between the certificate served on a connection and the owner of the request handled on it**, which breaks cross-account fronting through that CDN.[^cloudfront] Other providers made comparable moves around the same period. Beyond what each provider's own current documentation states, this page does not claim any specific CDN's present-day behavior — enforcement and configuration options change, and an engagement should verify the current state against the provider directly rather than assume fronting does or does not work.

## How defenders detect it

- **SNI/Host mismatch.** Where a defender can inspect inside TLS — typically at a TLS-terminating proxy they control — the mismatch between the handshake SNI and the decrypted Host header is the direct signature. ATT&CK's own detection guidance for this technique is that "If it is possible to inspect HTTPS traffic, the captures can be analyzed for connections that appear to be domain fronting."[^t1090df]
- **Certificate transparency.** Certificates issued for fronting and redirector domains are logged. RFC 9162 describes Certificate Transparency as "publicly logging the existence of Transport Layer" Security server certificates "in a manner that allows anyone to audit" certificate issuance.[^rfc9162] A blue team or threat-intel group can watch CT logs for certificates on domains that resemble the client's, or that pair with known C2 infrastructure, and find operator fronts as they are issued ([c2 opsec](c2_opsec.md)).
- **CDN egress baselining.** A host that suddenly carries its only traffic of a kind to a CDN edge it has never used, especially with a beacon rhythm underneath ([beacons and implant comms](beacons_and_implant_comms.md)), is an anomaly even when the fronting name itself looks benign.

The engagement value is to record whether fronting was even possible against the chosen CDN at the time of the test, and if it was used, whether the client could have inspected the SNI/Host mismatch or spotted the front's certificate in CT.

## Further reading

- MITRE ATT&CK, *Proxy: Domain Fronting* (T1090.004): the technique and its detection note.
- RFC 6066 (SNI) and RFC 9162 (Certificate Transparency v2.0): the protocol facts the technique and its detection rest on.

## References

[^rfc6066]: D. Eastlake 3rd, *Transport Layer Security (TLS) Extensions: Extension Definitions*, RFC 6066, IETF, January 2011, section 3 Server Name Indication. https://www.rfc-editor.org/rfc/rfc6066.txt (accessed 2026-12-12).
[^t1090df]: MITRE, *Proxy: Domain Fronting*, MITRE ATT&CK, T1090.004. https://attack.mitre.org/techniques/T1090/004/ (accessed 2026-12-12).
[^cloudfront]: Colm MacCárthaigh, *Enhanced Domain Protections for Amazon CloudFront Requests*, AWS Security Blog, 2018. https://aws.amazon.com/blogs/security/enhanced-domain-protections-for-amazon-cloudfront-requests/ (accessed 2026-12-12).
[^rfc9162]: B. Laurie, E. Messeri and R. Stradling, *Certificate Transparency Version 2.0*, RFC 9162, IETF, December 2021, Abstract. https://www.rfc-editor.org/rfc/rfc9162.txt (accessed 2026-12-12).
