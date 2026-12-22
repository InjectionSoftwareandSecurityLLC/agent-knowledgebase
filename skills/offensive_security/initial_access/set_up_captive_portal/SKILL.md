---
name: set_up_captive_portal
description: >
  Stand up a rogue Wi-Fi access point and the captive-portal page it serves
  to connecting clients: configure the AP/impersonation platform, anonymize
  its egress, and build the client-side and server-side capture on the
  portal page. Use for an authorized wireless initial-access assessment.
sensitivity: public
wiki:
  - ../../../../wiki/offensive_security/initial_access/rogue_wifi_and_captive_portals.md
external: []
---

# Set Up Captive Portal

**Use this when:** an engagement's rules of engagement authorize a wireless initial-access test — impersonating or standing up an access point near the target's physical location and capturing what connecting clients submit.

## Rules
- Only against systems/people you are authorized in writing to test, within the agreed scope and rules of engagement ([work_within_scope](../../methodology/work_within_scope/SKILL.md)). Wireless and physical presence both carry extra risk — confirm the scope names the physical location and the SSIDs or network names in play, and treat any uncertain person or place as off-limits per [work_within_scope](../../methodology/work_within_scope/SKILL.md#decisions).
- Decide the operation mode before switching on: **Passive** (respond only to a client's direct request for a saved network — stealthier, lower coverage) or **Active** (broadcast the full impersonated-AP pool — louder, catches more devices). Don't default to Active without a reason.
- Anonymize the platform's own egress (updates, reporting, any cloud link) before it's live in the field — the device broadcasts continuously and is physically exposed in a way a remote phishing or C2 server is not.
- Build the captive portal's capture on both ends, same as any other credential-capture page: a client-side handler that intercepts the submit and a server-side endpoint that logs it ([build_landing_page](../build_landing_page/SKILL.md)). Send captured fields as a POST body, never as a GET query string.
- Keep a timestamped log of every client that associated and everything the portal captured, for the engagement's own record.
- Remove the AP and destroy captured data on the schedule the rules of engagement set, same as any other engagement asset.

## Steps
1. Confirm the scope covers the physical location, the SSIDs to impersonate or create, and the operation mode (passive/active).
2. Set up the platform's outbound VPN or anonymized egress before bringing the AP live — on a WiFi Pineapple, a module such as [OpenVPNConnect](https://github.com/3ndG4me/OpenVPNConnect) tunnels the device's own traffic so it doesn't trace back to the operator's real network.
3. Configure the impersonation feature for the objective: Impersonate APs (reconnect previously-saved networks), Open AP, Evil WPA, or Evil Enterprise — see [rogue_wifi_and_captive_portals](../../../../wiki/offensive_security/initial_access/rogue_wifi_and_captive_portals.md#rogue-ap-platforms-the-wifi-pineapple) for what each does.
4. Build the captive portal page: the login form or branded page the pretext calls for, a client-side handler that intercepts the submit and reads the fields, and a server-side endpoint that logs the POST body.
5. If the platform has a built-in campaign/reporting mode, use it to scope the assessment to a defined window and generate the engagement's report automatically rather than hand-tracking associations.
6. Bring the AP live for the authorized window only; monitor associations and captures in real time against the scope.
7. At the end of the window, take the AP down, pull the logs and captured data off the device, and remove them from the device per the rules of engagement.

## Decisions
- If the objective is reconnaissance only (who's nearby, what networks they trust) → Passive mode, no captive portal needed; see [rogue_wifi_and_captive_portals](../../../../wiki/offensive_security/initial_access/rogue_wifi_and_captive_portals.md).
- If the target uses WPA-Enterprise and the objective is to catch misconfigured clients → Evil Enterprise mode with automatic account authorization, not a static captive portal.
- If a connected client's data would reveal a third party not in scope → stop capturing from that client and report it, per [work_within_scope](../../methodology/work_within_scope/SKILL.md#decisions).
- If unsure → grill the maintainer.
