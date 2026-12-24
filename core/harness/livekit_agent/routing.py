"""Pure per-turn model routing for the LiveKit pipeline."""
import re

MIN_COMPLEX_WORDS = 30

COMPLEX_PATTERN = re.compile(
    r"\b(?:vision|camera|webcam|image|photo|picture|screenshot|"
    r"search|browse|browser|web|website|url|lookup|look up|news|latest)\b"
)


def route_model(text: str, cfg) -> str:
    value = text or ""
    if len(value.split()) >= MIN_COMPLEX_WORDS or COMPLEX_PATTERN.search(value):
        return cfg.main_model
    return cfg.cheap_model
