---
sensitivity: public
---

# Applications

How different kinds of application are built: the loop, model or platform at the heart of each, and the constraints that shape its code. The matching how-to skills are in [skills/engineering/applications](../../../skills/engineering/applications/README.md).

| Article | What it explains |
|---|---|
| [Command-Line Interface Design](command_line_interface_design.md) | Argument grammar, stdout vs stderr, exit codes, and tools that compose and script |
| [Terminal User Interfaces](terminal_user_interfaces.md) | Full-screen terminal apps: the render loop, raw mode, restoring the terminal, when a TUI is worth it |
| [Desktop Apps](desktop_apps.md) | Web-stack shells (Tauri, Electron) vs native, the UI/backend trust boundary, packaging and signing |
| [Mobile Apps](mobile_apps.md) | Native vs cross-platform vs web wrapper, the OS-managed lifecycle, battery/network reality, store review |
| [Browser Extensions](browser_extensions.md) | The WebExtensions model: manifest, background worker, content scripts, message passing, permissions, MV3 lifecycle |
| [Embedded and Microcontrollers](embedded_and_microcontrollers.md) | The bare-metal super-loop and interrupts, static memory, memory-mapped registers, when to add an RTOS |
| [Game Loops and Engines](game_loops_and_engines.md) | The real-time loop, fixed timestep decoupled from rendering, and engine vs framework vs hand-rolled |
| [Audio Programming](audio_programming.md) | Samples and buffers, the real-time callback that must never block, latency vs dropouts |
| [Graphics Pipelines](graphics_pipelines.md) | Vertices through coordinate spaces to clip space, rasterisation into fragments, the shaders you write, why the GPU |
| [Network Protocols and Custom Servers](network_protocols_and_custom_servers.md) | Framing a byte stream into messages, text vs binary, request/response vs streaming, versioning, prefer a standard |
| [Localization and Internationalization](localization.md) | Externalising strings, never concatenating sentences, locale-aware plurals/dates/sorting via CLDR/ICU |

Skills for this domain: [skills/engineering/applications](../../../skills/engineering/applications/README.md).
