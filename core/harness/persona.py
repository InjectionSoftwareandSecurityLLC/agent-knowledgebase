"""Configurable assistant persona for KB Harness (name, wake words, greeting, voice prompt).

Defaults to a neutral "Assistant" persona so open-source installations never inherit
personal names or custom prompts, while honoring any custom persona configured in
`~/.config/kb-harness/config.json` (e.g. name, aliases, greeting, voice_prompt).
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

DEFAULT_PERSONA_NAME = "Assistant"


@dataclass
class PersonaConfig:
    name: str = DEFAULT_PERSONA_NAME
    aliases: list[str] = field(default_factory=list)
    greeting: str = ""
    voice_prompt: str = ""
    system_prompt: str = ""
    default_voice: str = ""

    @property
    def display_name(self) -> str:
        return (self.name or DEFAULT_PERSONA_NAME).strip() or DEFAULT_PERSONA_NAME

    @property
    def effective_greeting(self) -> str:
        if self.greeting.strip():
            return self.greeting.strip()
        return f"{self.display_name} here."

    @property
    def effective_voice_prompt(self) -> str:
        if self.voice_prompt.strip():
            return self.voice_prompt.strip()
        return (
            f"[KB-HARNESS VOICE] This message was spoken aloud. Answer as {self.display_name}: "
            "clear, concise, and helpful. The user hears you, so keep them informed. "
            "(1) If the request needs work (editing files, running commands, research), FIRST write "
            "one short plain sentence that acknowledges it and says what you're about to do, BEFORE "
            "any tool use; it is read aloud at once so the user knows you're working. "
            "(2) When the work is done, open your final message with a spoken brief: ONE short "
            "paragraph (1-3 plain sentences, under about 50 words, no Markdown, lists, code or URLs) "
            "saying what you did or didn't do, or the gist of the answer. If no work is needed, "
            "skip the acknowledgment and just open with the brief. Only the acknowledgment and the "
            "brief are read aloud. After a blank line, give the full reply as you normally would "
            "(details, Markdown, code, links as needed); the user reads that on screen. If the "
            "brief says everything, stop there."
        )

    @property
    def wake_phrases(self) -> list[str]:
        phrases = [self.display_name]
        for a in self.aliases:
            s = str(a).strip()
            if s and s not in phrases:
                phrases.append(s)
        return phrases


def load_persona(cfg_data: dict[str, Any] | None = None) -> PersonaConfig:
    raw = (cfg_data or {}).get("persona") if isinstance(cfg_data, dict) else {}
    if not isinstance(raw, dict):
        raw = {}
    aliases = raw.get("aliases") if isinstance(raw.get("aliases"), list) else []
    return PersonaConfig(
        name=str(raw.get("name") or "").strip() or DEFAULT_PERSONA_NAME,
        aliases=[str(a).strip() for a in aliases if str(a).strip()],
        greeting=str(raw.get("greeting") or "").strip(),
        voice_prompt=str(raw.get("voice_prompt") or "").strip(),
        system_prompt=str(raw.get("system_prompt") or "").strip(),
        default_voice=str(raw.get("default_voice") or "").strip(),
    )
