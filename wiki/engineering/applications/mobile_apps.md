---
title: Mobile Apps
summary: "The decision that shapes a mobile project — native (Swift/Kotlin) vs cross-platform (Flutter, React Native) vs a web wrapper — plus the constraints every mobile app lives under: a managed lifecycle, battery and network you don't control, app-store review, and the OS killing you at will."
sensitivity: public
skills: []
external: []
last_verified: 2026-12-11
---

# Mobile Apps

> **In short:** The first decision is the toolkit. **Native** (Swift/SwiftUI on iOS, Kotlin/Jetpack Compose on Android) gives full platform access and the best feel at the cost of two codebases. **Cross-platform** (Flutter, React Native) shares one codebase across both; Flutter draws its own widgets with its own rendering engine, React Native drives the platform's native views from JavaScript. A **web wrapper** (Capacitor, or a PWA) ships your web app in a shell. Whatever you pick, a mobile app lives under constraints a desktop or server app doesn't: an OS-managed lifecycle that can suspend or kill you at any time, battery and data you must respect, and an app-store review gate between you and your users.

## Choosing a toolkit

| Approach | What it is | Best when |
|---|---|---|
| **Native** | Swift/SwiftUI (iOS), Kotlin/Compose (Android) | Platform feel and full API access matter; you have the team for two codebases; heavy device integration (camera, sensors, background). |
| **Cross-platform** | Flutter, React Native — one codebase, both stores | You want one team and fast iteration; most screens are your own UI, not deep platform widgets. |
| **Web wrapper / PWA** | Capacitor/Cordova shell, or an installable PWA | You already have a web app and need a store presence or a few native capabilities. |

Flutter's own overview describes it as rendering its UI itself rather than wrapping platform controls — it ships a rendering engine and draws every widget, which is why a Flutter app looks identical on both platforms.[^flutter] React Native instead renders real native views, so it inherits the platform look. That difference — *draw our own* vs *drive the platform's* — is the core trade-off among cross-platform tools.

## The lifecycle you don't control

The defining constraint of mobile is that **the OS owns your process.** Your app is foreground, then backgrounded when the user switches away, then **suspended** (frozen, still in memory), and the system may **kill it without warning** to reclaim resources. You get lifecycle callbacks at each transition. Two rules follow:

- **Save state on the way out, restore on the way in.** Assume you will be killed while backgrounded; the user expects to return exactly where they left off. Never hold important state only in memory.
- **Don't expect to run in the background.** Background execution is tightly limited on both platforms. Long work uses the platform's constrained background APIs (background tasks, push-triggered work), not a thread you keep alive.

## Resource and network reality

- **Battery and CPU:** wake the radio and GPS as little as possible; batch network calls; do nothing on a timer you don't need.
- **Network is hostile:** assume it is slow, metered, intermittent, and sometimes absent. Design for offline — cache, queue writes, and sync when connectivity returns. This is the offline-first / sync problem; a local store plus a reconciliation strategy ([choosing a data store](../data/choosing_a_data_store.md)).
- **Screens and input vary** enormously; layouts must be responsive, like [CSS cascade and layout](../web/css_cascade_and_layout.md) on the web.

## Permissions, privacy and the store

Access to camera, location, contacts, notifications and the like requires an explicit user grant at runtime that can be refused or revoked — handle the denied path gracefully. Both stores impose a **review process** and policy rules (privacy disclosures, content, payment) that gate release and updates; budget for it in your release plan ([release and deployment](../build_and_release/deployment_strategies.md)). Treat anything stored on-device as reachable by an attacker with the device; sensitive data belongs in the platform keychain/keystore, a security concern filed under the security domain, not here.

## Footnotes

[^flutter]: Flutter documentation, *Architectural overview*. https://docs.flutter.dev/resources/architectural-overview (accessed 2026-12-11).
