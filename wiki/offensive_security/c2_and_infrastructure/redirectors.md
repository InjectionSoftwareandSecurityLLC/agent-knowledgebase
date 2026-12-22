---
title: Redirectors
summary: "What a redirector is and why operators put one in front of C2, the dumb-pipe/filtering distinction, serverless and cloud variants, and how defenders fingerprint a redirector and reach the server behind it."
sensitivity: public
skills:
  - ../../../skills/offensive_security/c2_and_infrastructure/deploy_redirector/SKILL.md
external: []
last_verified: 2026-12-12
---

# Redirectors

> **In short:** A redirector is an intermediary host that sits between the target and the real C2 server, so the implant talks to a cheap, disposable front instead of the operator's server. MITRE ATT&CK files this under Proxy (T1090): directing traffic through an intermediary "to avoid direct connections to their infrastructure."[^t1090] Redirectors come in two kinds — dumb-pipe forwarders and filtering redirectors — and defenders fingerprint them by what they forward, how their TLS answers, and where a filtered request is sent when the rules do not match.

A redirector protects the C2 server two ways: it hides the server's real address from anyone who inspects the implant or captures its traffic, and it absorbs the takedown when the front is burned, leaving the server to pick up a new redirector. ATT&CK's Proxy technique describes exactly this motive — using an intermediary "to avoid direct connections to their infrastructure," to "provide resiliency in the face of connection loss," and to "ride over existing trusted communications paths."[^t1090]

## Where redirectors sit in ATT&CK

- **External Proxy (T1090.002)** is the redirector case: an intermediary "to act as an intermediary for network communications to a command and control server to avoid direct connections to their infrastructure," used "to mask the destination of C2 traffic."[^t1090ext]
- **Internal Proxy (T1090.001)** is the same idea *inside* a compromised network — one foothold relaying for others "to reduce the number of simultaneous outbound network connections."[^t1090int] A single egress point for many hosts is itself a detection: lateral C2 converging on one internal node.
- **Domain Fronting (T1090.004)** is a redirector that borrows a CDN's reputation; it has its own page because its detection story is distinct ([domain fronting and CDN](domain_fronting_and_cdn.md)).[^t1090df]

## Dumb pipe vs. filtering

A practitioner reference frames the choice cleanly: "Redirectors can best be described as fitting into one of two categories: dumb pipe or filtering."[^bsoj]

- **Dumb pipe** redirectors blindly forward whatever arrives to the back-end host. They stand up fast but exercise no control over what they pass. The same reference is blunt about the limit: "dumb pipe redirection will buy you some time by obfuscating your C2 server's true IP address, but it is unlikely to seriously hamper defender investigations."[^bsoj] A defender who captures the implant's destination still reaches a live forwarder that will relay their probe straight to the server.
- **Filtering** redirectors apply rules: forward a request only if its URI, method, user-agent or source matches the expected profile, and send everything else somewhere innocuous (a real website, a 404). This is what makes a redirector hostile to investigation — a defender's manual probe does not match the operator's profile, so it never reaches the server and instead sees a decoy.

The filtering behavior is both the point and the tell. A host that serves one thing to a specific user-agent and URI and something entirely different to everyone else is behaving unlike a normal web server, and that conditional response is a hunting signal.

## Serverless and cloud redirectors

Operators increasingly place redirectors on managed platforms so there is no server to own or clean up. ATT&CK's Serverless sub-technique (T1583.007) describes using "serverless cloud infrastructure, such as Cloudflare Workers, AWS Lambda functions, or Google Apps Scripts," which can "respond directly to infected machines or to Proxy traffic to an adversary-owned command and control server," and notes the traffic "will appear to come from subdomains of common cloud providers," making it "difficult to distinguish from ordinary traffic."[^t1583serverless] A public write-up demonstrates the pattern with an AWS Lambda function acting as a redirector for a commodity C2.[^xpn]

The maintainer's course materials show the engineering form of this: a `serverless-redirector` built as a Flask application deployed to a serverless platform, with an older Go-based serverless redirector alongside it.[^serverless] The infrastructure-as-code pattern that provisions and tears these down is covered in [infrastructure automation](infrastructure_automation.md), where the maintainer's `terraform-offsec` holds Terraform configurations for offensive tooling.[^terraform]

## How defenders fingerprint a redirector

- **Conditional responses.** As above, a host that forwards only matching requests and decoys the rest reveals itself under varied probing. Comparing responses to a crafted request versus a normal one exposes the filter.
- **TLS fingerprint of the front.** A redirector still terminates (or passes through) TLS, and the stack behind it answers handshakes. JARM-style active fingerprinting can match the front, or the server behind a pass-through front, to a known C2 profile regardless of the domain presented ([C2 frameworks](c2_frameworks.md)).[^jarm]
- **Reputation and age of the front.** A newly registered domain or a fresh cloud subdomain carrying the only traffic of its kind from a host is an anomaly a defender can score ([c2 opsec](c2_opsec.md)).
- **Chasing the hop.** Against a dumb pipe, following the traffic simply reaches the server; against a filtering redirector, defenders instead characterise the filter and look for the second destination the matching traffic goes to.

The engagement value is to record which of these the chosen redirector would have failed: whether it filtered, what it decoyed to, what its front's TLS fingerprint was, and how fresh its domain was.

## Further reading

- MITRE ATT&CK, *Proxy* (T1090) and its sub-techniques: the taxonomy redirectors fall under.
- [Domain fronting and CDN](domain_fronting_and_cdn.md): the CDN-backed redirector and its post-2018 limits.
- [Infrastructure automation](infrastructure_automation.md): provisioning redirectors as disposable, scripted infrastructure.

## References

[^t1090]: MITRE, *Proxy*, MITRE ATT&CK, T1090. https://attack.mitre.org/techniques/T1090/ (accessed 2026-12-12).
[^t1090ext]: MITRE, *Proxy: External Proxy*, MITRE ATT&CK, T1090.002. https://attack.mitre.org/techniques/T1090/002/ (accessed 2026-12-12).
[^t1090int]: MITRE, *Proxy: Internal Proxy*, MITRE ATT&CK, T1090.001. https://attack.mitre.org/techniques/T1090/001/ (accessed 2026-12-12).
[^t1090df]: MITRE, *Proxy: Domain Fronting*, MITRE ATT&CK, T1090.004. https://attack.mitre.org/techniques/T1090/004/ (accessed 2026-12-12).
[^bsoj]: Jeff Dimmock, *HTTPS Payload and C2 Redirectors*, bluescreenofjeff.com, 12 April 2018, section Dumb Pipe Redirection. https://bluescreenofjeff.com/2018-04-12-https-payload-and-c2-redirectors/ (accessed 2026-12-12).
[^t1583serverless]: MITRE, *Acquire Infrastructure: Serverless*, MITRE ATT&CK, T1583.007. https://attack.mitre.org/techniques/T1583/007/ (accessed 2026-12-12).
[^xpn]: Adam Chester (XPN), *AWS Lambda Redirector*, XPN Infosec Blog, 25 February 2020. https://blog.xpnsec.com/aws-lambda-redirector/ (accessed 2026-12-12).
[^serverless]: 3ndG4me, *Offensive-Security-Engineering*, GitHub, folder `serverless-redirector` (Flask) and `golang-serverless-redirector-old`. https://github.com/3ndG4me/Offensive-Security-Engineering (accessed 2026-12-12).
[^terraform]: Injection Software and Security LLC, *terraform-offsec* ("Terraform Configurations for Offensive Security tooling"), GitHub (repository description). https://github.com/InjectionSoftwareandSecurityLLC/terraform-offsec (accessed 2026-12-12).
[^jarm]: Salesforce, *jarm*, GitHub. https://github.com/salesforce/jarm (accessed 2026-12-12).
