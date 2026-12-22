---
title: Desktop Apps
summary: "Native toolkits, Electron, Tauri and plain webviews compared: what each one actually ships, where the trust boundary sits, and what packaging, signing and updating involve."
sensitivity: public
skills:
  - ../../../skills/engineering/applications/ship_desktop_app/SKILL.md
external: []
last_verified: 2026-12-11
---

# Desktop Apps

> **In short:** There are four ways to build a desktop application: a native toolkit for each platform, Electron (your web code plus a bundled Chromium and Node.js), Tauri (your web code plus the system's webview and a Rust backend), or your own thin shell around a webview. They differ in what ships inside the installer, who patches the browser engine, and how much the web page is trusted. Whichever you pick, a user-facing app still needs signing and an update path.

A desktop app is a long-running program with windows, files and system integration, installed on a machine you do not control. That last part drives most of the decisions: the installer size, the way security fixes reach users, and what happens when the operating system warns about an unsigned program.

## The four approaches

**Native.** The app uses the toolkit its operating system vendor provides, or a cross-platform toolkit written in a systems language. You get platform behaviour and the smallest runtime, and you write each platform's user interface separately or accept a toolkit's look. This page does not go further into native toolkits; their documentation is the primary source.

**Electron.** Its own introduction says it "is a framework for building desktop applications using JavaScript, HTML, and CSS", and that by "embedding Chromium and Node.js into its binary" it lets you maintain one JavaScript codebase across platforms.[^electron] The browser engine travels with your app.

**Tauri.** Tauri builds "tiny, fast binaries" for desktop and mobile; any frontend that compiles to HTML, JavaScript and CSS can be used, with Rust, Swift or Kotlin for backend logic.[^tauri] It does not bundle a browser. It relies on the operating system's webview, which keeps binaries small and, in the project's words, makes it "very small because they use the OS's webview".[^tauriarch] Underneath are two Rust libraries: TAO, for creating windows, and WRY, a cross-platform webview rendering library that decides which webview is used on each platform.[^tauriarch]

**A webview of your own.** The webviews themselves are platform components. Microsoft's WebView2 control embeds HTML, CSS and JavaScript in a native app and uses Microsoft Edge as the rendering engine; its documentation places hybrid apps, "such as WebViews and Electron", between websites and fully native apps.[^webview2] Apple's WKWebView is the equivalent control for embedding interactive web content in a native app, for example an in-app browser.[^wk] A small native program with one webview is the lightest version of the hybrid idea, and it is also what Tauri automates.

## What differs in practice

| | Native | Electron | Tauri | Own webview |
|---|---|---|---|---|
| Browser engine | None | Bundled Chromium | The OS's webview | The OS's webview |
| Backend language | The toolkit's | Node.js | Rust | Whatever hosts it |
| Who patches the engine | The OS | You, by releasing a new version | The OS vendor | The OS vendor |
| Same rendering everywhere | Not applicable | Yes | No: three engines | No |

The "who patches" row is the real trade-off, and the Tauri documentation states its side of it. The project observed that webview and OS package maintainers "are on average significantly faster to patch and roll out security patched Webview releases than application developers who bundle the WebView directly", while adding that it does not consider bundling "inherently insecure".[^taurisec] Electron's own answer is to keep releases frequent: its cadence between major versions is eight weeks, and the team supports the latest three stable majors, so an Electron app that does not update falls out of support within about half a year.[^timelines] Reading that as a cost, a bundled engine is a maintenance commitment, not a one-time choice. WebView2 offers both models: an evergreen runtime kept current by Microsoft, or a fixed version you package yourself.[^webview2]

Using the system webview means testing on each platform's engine, because behaviour and supported web features differ between them. Electron's bundled Chromium removes that variable.

## Process model and the trust boundary

A web page inside a desktop app is code, and the question is how much power it has.

Electron has a single main process, which "runs in a Node.js environment" and manages windows; each `BrowserWindow` loads a page in a separate renderer process.[^process] A preload script runs in the renderer before the page loads, with access to Node.js APIs, and is the place to expose a narrow, named API to the page with `contextBridge` instead of handing over Electron itself.[^process] Electron's security checklist begins with the points that matter most: load only secure content, do not enable Node.js integration for remote content, and enable context isolation in all renderers.[^security]

Tauri draws the same line differently. Its security model separates Rust code written for the application core from frontend code in the webview. Code in the webview "has only access to exposed system resources via the well-defined IPC layer", and which core commands it may call is restricted by capabilities declared in the application configuration.[^taurisec]

The shared idea: treat everything the page can call as an API exposed to untrusted input, and expose as little as the app needs. The browser-side risks are in [Browser Security](../secure_coding/browser_security.md); the page itself is ordinary [web code](../web/README.md).

<!-- check: skip: needs the Electron runtime, which is not installed here -->
```js
// preload.js: runs before the page, with access to Node
const { contextBridge, ipcRenderer } = require('electron')

// Expose one named function, not ipcRenderer itself.
contextBridge.exposeInMainWorld('app', {
  openFile: () => ipcRenderer.invoke('dialog:openFile'),
})
```

The page can now call `window.app.openFile()` and nothing else from the main process.

## Packaging, signing and updates

An installer is the unit users receive. Electron Forge packages and "makes" distributables.[^packaging] Tauri bundles per platform and lists Debian packages, Snap, AppImage, Flatpak, RPM and the AUR for Linux, DMG for macOS, and installers for Windows.[^tauridist]

Sign what you ship. Electron's documentation says both Windows and macOS prevent users from running unsigned applications, and that running one means going through "multiple advanced and manual steps". On macOS it takes two steps: code signing, then notarization, where Apple's automated systems check the app; this needs a paid Apple Developer Program membership.[^signing] The requirements for Windows certificates have changed in recent years, and the Electron page describes the state at the time it was written; check the current rules before buying a certificate.

Updates need a plan on day one. Electron's officially supported route uses the built-in Squirrel framework through its `autoUpdater` module, with `update-electron-app` as a drop-in way to configure it from release metadata.[^updates] Tauri's core crate manages the updating process.[^tauriarch] Whatever the mechanism, the update channel is the most powerful path into your users' machines: serve it over HTTPS and sign the update payloads.

## Choosing

- A small utility that mainly shows a web UI and wants a small download: Tauri or a webview shell, if you can test on each system webview.
- An app that needs identical rendering and a full Node.js ecosystem, and can afford the download and the update cadence: Electron.
- An app that needs deep platform integration, or the best performance and accessibility on one platform: native.
- A page that already works in a browser and needs only a window: ask whether a progressive web app does the job.

## Traps

- **A bundled browser nobody updates.** Plan the update cadence before you ship the first build.
- **Remote content in a privileged window.** Never load third-party pages into a window that has Node access.
- **Exposing a generic bridge.** One `invoke(channel, args)` function that forwards anywhere gives the page the whole backend.
- **Unsigned builds in testing only.** Signing problems surface at release; do it in CI from the start.
- **Assuming one engine.** With a system webview, test on every target platform.

## References

[^electron]: OpenJS Foundation and Electron contributors, *Introduction*, Electron documentation. https://www.electronjs.org/docs/latest/ (accessed 2026-12-11).
[^tauri]: Tauri contributors, *What is Tauri?*, Tauri 2.0 documentation. https://v2.tauri.app/start/ (accessed 2026-12-11).
[^tauriarch]: Tauri contributors, *Tauri Architecture*, Tauri 2.0 documentation. https://v2.tauri.app/concept/architecture/ (accessed 2026-12-11).
[^taurisec]: Tauri contributors, *Security*, Tauri 2.0 documentation, Trust Boundaries and (Not) Bundling WebViews. https://v2.tauri.app/security/ (accessed 2026-12-11).
[^webview2]: Microsoft, *Introduction to Microsoft Edge WebView2*, Microsoft Learn. https://learn.microsoft.com/en-us/microsoft-edge/webview2/ (accessed 2026-12-11).
[^wk]: Apple, *WKWebView*, Apple Developer Documentation. https://developer.apple.com/documentation/webkit/wkwebview (accessed 2026-12-11).
[^timelines]: OpenJS Foundation and Electron contributors, *Electron Releases*, Electron documentation. https://www.electronjs.org/docs/latest/tutorial/electron-timelines (accessed 2026-12-11).
[^process]: OpenJS Foundation and Electron contributors, *Process Model*, Electron documentation. https://www.electronjs.org/docs/latest/tutorial/process-model (accessed 2026-12-11).
[^security]: OpenJS Foundation and Electron contributors, *Security*, Electron documentation. https://www.electronjs.org/docs/latest/tutorial/security (accessed 2026-12-11).
[^packaging]: OpenJS Foundation and Electron contributors, *Packaging Your Application*, Electron documentation. https://www.electronjs.org/docs/latest/tutorial/tutorial-packaging (accessed 2026-12-11).
[^tauridist]: Tauri contributors, *Distribute*, Tauri 2.0 documentation. https://v2.tauri.app/distribute/ (accessed 2026-12-11).
[^signing]: OpenJS Foundation and Electron contributors, *Code Signing*, Electron documentation. https://www.electronjs.org/docs/latest/tutorial/code-signing (accessed 2026-12-11).
[^updates]: OpenJS Foundation and Electron contributors, *Updating Applications*, Electron documentation. https://www.electronjs.org/docs/latest/tutorial/updates (accessed 2026-12-11).
