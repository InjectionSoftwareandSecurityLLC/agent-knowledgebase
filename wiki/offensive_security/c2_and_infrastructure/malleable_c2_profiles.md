---
title: Malleable C2 Profiles
summary: "What a Malleable C2 profile configures — HTTP metadata, headers, URIs, keying, user-agent, sleep and jitter — how a profile makes beacon traffic look like a chosen web app, and how defenders fingerprint a framework and a profile from its wire signature."
sensitivity: public
skills:
  - ../../../skills/offensive_security/c2_and_infrastructure/design_c2_profile/SKILL.md
  - ../../../skills/offensive_security/c2_and_infrastructure/stand_up_c2/SKILL.md
external:
  - path: ../../offensive_security/c2_and_infrastructure/beacons_and_implant_comms.md
    by: author
    summary: Callback cadence, jitter and protocol levers; this page covers the configurable wire shape on top of them.
  - path: ../../offensive_security/c2_and_infrastructure/redirectors.md
    by: author
    summary: Where a profile's traffic is forwarded and how a redirector filters it.
last_verified: "2026-12-12"
---

# Malleable C2 Profiles

> **In short:** A Malleable C2 profile is a configuration that re-shapes an implant's HTTP(S) traffic so it resembles a chosen legitimate web application instead of a stock C2 framework signature. It controls the request line, headers, user-agent, URI, session keying, and sleep/jitter behaviour. Defenders fingerprint two things: the *framework* (which C2 product is in use) and the *profile* (a specific operator configuration), and each is identifiable from the wire. This page is about what a profile actually controls and how that choice is both camouflage and a detection signal.

## What a profile configures

A profile is declarative, not code: it tells the implant how to format its application-layer callbacks.[^t1071] The main levers are shared across profile-based frameworks (Cobalt Strike's Malleable C2, and similar per-framework equivalents):

- **HTTP request line and URI**: the path(s) the beacon requests (`/`, `/images/logo.png`, `/api/v1/status`), and the HTTP method.
- **Headers**: the `Host`, `User-Agent`, `Referer`, `Content-Type`, and custom headers the beacon sends — often copied from the target web app so a host-allowlist or proxy sees familiar values.
- **Session keying**: how the beacon derives its per-session key (from metadata, IP, or a static value), which determines whether traffic is stable across callbacks.
- **Metadata encoding**: how the beacon's identifying data (OS, user, PID, session key) is embedded in the first request, often in a cookie, header, or a specific part of the URI.
- **Sleep and jitter**: how long the beacon waits between callbacks and how much it randomises that interval — the timing levers covered in [beacons and implant comms](beacons_and_implant_comms.md).
- **Data transforms**: how tasking and output are encoded/encrypted on the wire (base64, custom transforms, a chosen key), distinct from the payload encryption in [payload encoding and encryption](../../offensive_security/offensive_development/payload_encoding_and_encryption.md).

## Camouflage vs. signature

A well-built profile makes the beacon's requests look like the target's own web traffic: the same user-agent as the app's normal clients, a plausible URI, headers that match. That is the camouflage value.

But a profile is also a *signature* the moment it is shared or reused. Defenders collect known profiles and their exact request shapes; a beacon that matches a published profile is trivially identified. The trade-off is real: a stock profile is easy to recognise, a heavily custom one is harder to build and maintain but blends better with the target. The engagement should record which profile was used and why, because that is exactly what the blue team's hunting would compare against.

## How defenders fingerprint

- **Framework detection**: known defaults (default URIs, user-agents, header ordering, keying) identify the C2 product. A beacon that uses a framework's stock profile is identifiable before any content is decoded.
- **Profile detection**: once the framework is known, the specific profile is matched against published profile collections; a profile that matches a known one is attributed to that operator or course/team.
- **Content inspection vs. traffic analysis**: content inspection decodes the payload and sees framework markers; traffic analysis (as in [beacons and implant comms](beacons_and_implant_comms.md)) catches rhythm and request shape even when content is encrypted.

## The decision

The operator's choice is a fit-for-purpose call, not "customise everything":

- A **stock profile** stands up fast, is easy to operate, and is easy to fingerprint.
- A **lightly customised profile** (change the user-agent and URI) defeats lazy signature matching while staying maintainable.
- A **fully custom profile** mirrors the target's web app closely and is the hardest to fingerprint, but costs effort and is the most likely to be reused (and therefore eventually published and fingerprinted) by a team.

Record the profile decision and its rationale in the engagement notes, per [c2 opsec](c2_opsec.md), so the blue team can see what was changed and why.

## References

[^t1071]: MITRE ATT&CK, *Application Layer Protocol*, Technique T1071, Enterprise. https://attack.mitre.org/techniques/T1071/ (accessed 2026-12-12).
