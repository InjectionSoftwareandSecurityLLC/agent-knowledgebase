---
name: ship_desktop_app
description: >
  Build and ship a cross-platform desktop app: choosing a web-stack shell
  (Tauri/Electron) versus native, and the packaging, signing and update steps
  that turn a build into something users can install. Use when making or
  releasing a desktop application.
sensitivity: public
wiki:
  - ../../../../wiki/engineering/applications/desktop_apps.md
external: []
---

# Ship a Desktop App

**Use this when:** you're starting a desktop app or getting one ready to distribute. Background and the toolkit trade-offs are in [desktop apps](../../../../wiki/engineering/applications/desktop_apps.md).

## Choosing the shell
- **Already have a web UI, or the team is web-first →** a web-stack shell (Tauri, Electron). Tauri uses the OS webview and a Rust backend (small binaries); Electron bundles Chromium (largest, most predictable). Check the maintainer's existing desktop work before picking (projects (not included in this export)).
- **Need top performance, deep OS integration, or smallest footprint →** native or a native-GUI toolkit.
- Decide once, early — it's expensive to switch.

## Build the app itself
- Keep the UI and the privileged/system layer separate, and treat messages between them as a trust boundary — the renderer handles untrusted content (web pages, files), the backend does privileged work. Expose the **narrowest** command surface from backend to UI, not a general bridge.
- Persist user data in the OS's standard per-user app-data location, never next to the binary.
- Make the app work offline; a desktop app that needs the network to start will frustrate users.

## Package and distribute (the part people skip)
1. **Produce a per-OS installer:** `.dmg`/`.app` (macOS), `.msi`/`.exe` (Windows), `.deb`/`.AppImage`/Flatpak (Linux). One build per target OS/arch.
2. **Code-sign, and notarize on macOS.** Unsigned apps hit scary OS warnings or are blocked outright. This needs developer certificates — raise it early, it has lead time and cost.
3. **Set up auto-update** (e.g. the framework's updater) so you can ship fixes; wire it in before the first release, not after.
4. **Version every artifact** and keep release notes ([build_and_release](../../build_and_release/README.md)).

## Checklist
1. Shell choice made deliberately (web-stack vs native), and matches existing project conventions?
2. UI/backend split with a narrow command surface, renderer treated as untrusted?
3. Installers built for every target OS?
4. Signed (and notarized on macOS) so it installs without warnings?
5. Auto-update wired in and user data in the standard location?

Signing/notarization details and store policies change — verify against current vendor docs. If unsure about targets or distribution channel → grill the maintainer. Releasing anything public needs the maintainer's OK.
