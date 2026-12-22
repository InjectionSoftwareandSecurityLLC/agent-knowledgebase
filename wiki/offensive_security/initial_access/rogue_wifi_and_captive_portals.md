---
title: Rogue Wi-Fi and Captive Portals
summary: Getting initial access by impersonating a Wi-Fi network, the WiFi Pineapple's rogue-AP platform and campaign modes, and the captive-portal page that captures what a connecting client submits.
sensitivity: public
skills:
  - ../../../skills/offensive_security/initial_access/set_up_captive_portal/SKILL.md
external: []
last_verified: 2026-12-12
---

# Rogue Wi-Fi and Captive Portals

> **In short:** A rogue access point gets initial access by being the thing a target device connects to, not by attacking a target device directly. MITRE ATT&CK tracks this as its own initial-access technique, Wi-Fi Networks (T1669).[^t1669] A platform such as the WiFi Pineapple automates finding and impersonating the networks nearby devices already trust, and the captive portal page served to anyone who connects is where a credential or other data actually gets captured.

## Wi-Fi as an initial-access vector

ATT&CK's description covers both an open-network and a secured-network path: "Adversaries may gain initial access to target systems by connecting to wireless networks. They may accomplish this by exploiting open Wi-Fi networks used by target devices or by accessing secured Wi-Fi networks — requiring Valid Accounts — belonging to a target organization."[^t1669] The secured path falls back to [valid_accounts_and_credential_access](valid_accounts_and_credential_access.md); the rest of this article is about the open/impersonation path, which needs no credential at all.

Proximity is the one hard requirement ATT&CK names: "Establishing a connection to a Wi-Fi access point requires a certain level of proximity to both discover and maintain a stable network connection."[^t1669] ATT&CK also notes a way around that limit for a remote operator — compromising a separate dual-homed device (wired and wireless) first and using it as the bridge to the target's Wi-Fi, rather than operating in physical range.[^t1669] Once connected, the follow-on value is the same ATT&CK describes for any foothold: "Adversaries may perform Network Sniffing or Adversary-in-the-Middle activities for Credential Access or Discovery."[^t1669]

## Rogue AP platforms: the WiFi Pineapple

The WiFi Pineapple's own documentation describes the module that does the impersonation work, PineAP, directly: "PineAP is the center of the WiFi Pineapple's rogue access points, client management and filtering."[^pineap] Its capabilities map onto the ways a client device can be fooled into connecting:

- **Impersonate APs.** "Explicitly advertise lists of access points to instigate clients into connecting to previously saved networks" — the classic evil-twin trick: many client devices auto-reconnect to any SSID matching one they've joined before, without re-checking who's actually broadcasting it.[^pineap]
- **Open AP.** "Serve a basic, unencrypted Open access point, or automatically impersonate any Open access point requested by a client."[^pineap]
- **Evil WPA.** "Serve a new WPA network, or copy an existing WPA network. Capture partial handshakes to crack the WPA keys of unknown networks."[^pineap]
- **Evil Enterprise.** "Serve a WPA-Enterprise network with optional key exchange degradation. Coupled with automatic authorization of all accounts, identify misconfigured enterprise clients and capture credentials" — useful specifically against WPA-Enterprise clients that don't validate the authentication server's certificate before sending credentials.[^pineap]

PineAP's three operation modes trade stealth against coverage: **Passive** only responds to a client that directly requests a saved network and never advertises on its own; **Active** broadcasts every SSID in the impersonated-AP pool and answers any permitted request; **Advanced** lets every PineAP feature be configured individually.[^pineap] The device's built-in Campaigns feature packages this into a scoped, timed engagement mode. Its "Client Device Assessment - Passive" mode "Uses a passive PineAP mode to mimic access points only upon direct request," while "Client Device Assessment - Active" "Uses an active PineAP mode to broadcast an SSID pool, mimicking all access points listed," with new access points dynamically addable to that pool.[^campaigns] Both modes can be configured to let client devices actually associate, and both generate a JSON or HTML report of what happened.[^campaigns]

## Operator infrastructure: anonymized egress

Running a rogue AP puts the operator's hardware in the target's physical space, broadcasting continuously — a different exposure than a remote phishing or C2 server. `3ndG4me`'s [OpenVPNConnect](https://github.com/3ndG4me/OpenVPNConnect) is a WiFi Pineapple module built for exactly this: its README describes it as "a WiFi Pineapple Module that allows you to connect to an openvpn server from the module interface."[^ovc] It gives the Pineapple itself an outbound VPN tunnel so the device's own egress traffic — reporting home, pulling updates, any Cloud C² link — doesn't trace straight back to the operator's real network. This is infrastructure/OPSEC for the rogue-AP engagement, not the captive portal served to connecting clients; see [operational_security](../methodology/operational_security.md) for the general principle.

## The captive portal page

Getting a device to associate with the rogue AP is only half the vector. What actually captures something is the page served once the client is on the network — the same captive-portal pattern cafés and hotels use to show a login or terms page before granting internet access, repurposed to collect what's submitted to it. `3ndG4me`'s *Offensive Security Programming* course material gives the minimal shape of one: an HTML login form, a client-side handler that intercepts the submit event, and a server-side endpoint that receives the posted fields.[^oss-portal] The client-side half, adapted from that material to drop its debug logging and its specific collector call (discussed below):

<!-- check: skip: illustrative DOM/fetch snippet; needs a browser DOM and a running collector endpoint, not a Python/Go toolchain -->
```javascript
document.getElementById('loginForm').addEventListener('submit', function (e) {
    e.preventDefault();
    const username = document.getElementById('username').value;
    const password = document.getElementById('password').value;
    // Send the captured fields to a collector you control — see the note below on transport.
});
```

This follows the same two-sided pattern as [build_phishing_infrastructure](../../../skills/offensive_security/social_engineering/build_phishing_infrastructure/SKILL.md): intercept the submit, read the fields, send them to a collector, and log them server-side — a cloned page whose form still posts to a real destination captures nothing. **One transport choice matters more here than it looks:** the course's own example sends the captured fields as a GET request with the values in the URL's query string.[^oss-portal] Query-string GETs land in server access logs, browser history and any proxy sitting between the client and the collector in plain sight — a captured credential should travel as a POST body, not query parameters. The weakness is in that specific demo's transport, not in the client-side-intercept-plus-server-side-log pattern itself, which is sound.

## Handoff

A captive-portal credential capture is the same outcome as any other credential-harvesting landing page: it feeds [valid_accounts_and_credential_access](valid_accounts_and_credential_access.md). A rogue AP used instead for on-path positioning (sniffing, adversary-in-the-middle) rather than a captive portal feeds whatever the engagement's credential-access or discovery objective is — ATT&CK's own framing for what the connection is worth once it's made.[^t1669]

## References

[^t1669]: MITRE ATT&CK, *Wi-Fi Networks*, Technique T1669, Enterprise. https://attack.mitre.org/techniques/T1669/ (accessed 2026-12-12).
[^pineap]: Hak5, *PineAP*, WiFi Pineapple Mark VII Documentation, UI Overview. https://docs.hak5.org/wifi-pineapple/ui-overview/pineap (accessed 2026-12-12).
[^campaigns]: Hak5, *Campaigns*, WiFi Pineapple Mark VII Documentation, UI Overview. https://docs.hak5.org/wifi-pineapple/ui-overview/campaigns (accessed 2026-12-12).
[^ovc]: `3ndG4me`, *OpenVPNConnect*, README, GitHub. https://github.com/3ndG4me/OpenVPNConnect (accessed 2026-12-12).
[^oss-portal]: `3ndG4me`, *Offensive Security Programming*, `Web/Captive_Portal/js_data_capture.js`, GitHub (course/book support material for *Red Team Engineering*, No Starch Press, 2026). https://github.com/3ndG4me/Offensive-Security-Programming/blob/main/Web/Captive_Portal/js_data_capture.js (accessed 2026-12-12).
