---
sensitivity: public
---

# Initial Access

The technology layer's first step: turning what recon found into an actual foothold inside the target. Covers the payload and infrastructure side of every entry vector — what a phishing link or attachment delivers, a weakness in a public-facing service, an already-valid credential, and a rogue Wi-Fi network — and the point where that foothold hands off to command and control.

| Article | What it's for |
|---|---|
| [Initial Access Methods](initial_access_methods.md) | The overview: how initial access follows recon, the vectors MITRE ATT&CK groups under it, and which article covers which one. |
| [Phishing Payloads and Delivery](phishing_payloads_and_delivery.md) | The technical side of a phishing campaign's payload: attachment types, extension and icon spoofing, and the landing page a link delivers to. |
| [Malicious Documents](malicious_documents.md) | How a document becomes a payload — macros, template injection, and exploiting the reader application itself. |
| [Exploiting External Services](exploiting_external_services.md) | Getting in through a weakness in an internet-facing host, or through a remote-access service reached without a real exploit. |
| [Valid Accounts and Credential Access](valid_accounts_and_credential_access.md) | Using a credential that's already valid as a way in, and why it's the hardest initial-access vector to detect. |
| [Rogue Wi-Fi and Captive Portals](rogue_wifi_and_captive_portals.md) | Impersonating a Wi-Fi network, the WiFi Pineapple's rogue-AP platform, and the captive-portal page that captures what a connecting client submits. |
| [Payload Handoff to C2](payload_handoff_to_c2.md) | What has to happen for a landed payload to become a controllable implant, and exactly where initial access ends. |

Practical instructions for this subdomain are in its [skills](../../../skills/offensive_security/initial_access/README.md). The human side of the same campaigns — pretexting, OSINT, the lure itself — is [social_engineering](../social_engineering/README.md).
