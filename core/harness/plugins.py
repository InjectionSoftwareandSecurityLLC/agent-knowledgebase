"""Plugin and UI asset registry for KB Harness.

Replaces unconditional subsystem imports and ad-hoc HTML string replacement in
`server.py` with a declarative registry. Optional subsystems (Voice/TTS, LiveKit,
Colab GPU / Local LLM, Static Wiki Server) register their routes, lifecycle hooks,
CSP connect-src origins, and frontend JS/CSS assets here, and can be inspected or
toggled from Settings (`/api/plugins`).
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Callable


@dataclass
class HarnessPlugin:
    id: str
    label: str
    description: str
    optional: bool = True
    enabled: bool = True
    register_fn: Callable[..., Any] | None = None
    startup_fn: Callable[[], Any] | None = None
    shutdown_fn: Callable[[], Any] | None = None
    csp_fn: Callable[[], list[str]] | None = None
    js_assets: list[str] = field(default_factory=list)
    css_assets: list[str] = field(default_factory=list)
    requires_setup: bool = False
    status_fn: Callable[[], dict[str, Any]] | None = None


class PluginRegistry:
    def __init__(self) -> None:
        self._plugins: dict[str, HarnessPlugin] = {}

    def add(self, plugin: HarnessPlugin) -> HarnessPlugin:
        self._plugins[plugin.id] = plugin
        return plugin

    def get(self, plugin_id: str) -> HarnessPlugin | None:
        return self._plugins.get(plugin_id)

    def all(self) -> list[HarnessPlugin]:
        return list(self._plugins.values())

    def enabled(self) -> list[HarnessPlugin]:
        return [p for p in self._plugins.values() if p.enabled]

    def register_all(self, *args: Any, **kwargs: Any) -> None:
        for plugin in self.enabled():
            if plugin.register_fn is not None:
                plugin.register_fn(*args, **kwargs)

    def startup_all(self) -> None:
        for plugin in self.enabled():
            if plugin.startup_fn is not None:
                plugin.startup_fn()

    def shutdown_all(self) -> None:
        for plugin in reversed(self.enabled()):
            if plugin.shutdown_fn is not None:
                plugin.shutdown_fn()

    def csp_connect_src(self) -> list[str]:
        origins: list[str] = []
        for plugin in self.enabled():
            if plugin.csp_fn is not None:
                for origin in plugin.csp_fn() or []:
                    if origin and origin not in origins:
                        origins.append(origin)
        return origins

    def css_assets(self) -> list[str]:
        out: list[str] = []
        for plugin in self.enabled():
            for href in plugin.css_assets:
                if href not in out:
                    out.append(href)
        return out

    def js_assets(self) -> list[str]:
        out: list[str] = []
        for plugin in self.enabled():
            for src in plugin.js_assets:
                if src not in out:
                    out.append(src)
        return out

    def inject_html_assets(self, html: str, anchor: str = "</body>") -> str:
        """Declaratively inject enabled plugin stylesheets and scripts into index.html."""
        css_tags = [
            f'<link rel="stylesheet" href="{href}">'
            for href in self.css_assets()
            if href not in html
        ]
        js_tags = [
            f'<script src="{src}"></script>'
            for src in self.js_assets()
            if src not in html
        ]
        if css_tags and "</head>" in html:
            html = html.replace("</head>", "\n  ".join(css_tags) + "\n</head>", 1)
        if js_tags and anchor in html:
            html = html.replace(anchor, "\n  ".join(js_tags) + f"\n{anchor}", 1)
        return html

    def summary(self) -> list[dict[str, Any]]:
        rows = []
        for p in self.all():
            extra = {}
            if p.status_fn is not None:
                try:
                    extra = p.status_fn() or {}
                except Exception:
                    extra = {}
            rows.append({
                "id": p.id,
                "label": p.label,
                "description": p.description,
                "optional": p.optional,
                "enabled": p.enabled,
                "requires_setup": p.requires_setup,
                "status": extra,
            })
        return rows
