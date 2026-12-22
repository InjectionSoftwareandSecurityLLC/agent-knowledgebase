"""Pure per-turn model routing for the LiveKit pipeline."""
import re

MIN_COMPLEX_WORDS = 30

COMPLEX_PATTERN = re.compile(
    r"\b(?:vision|camera|webcam|image|photo|picture|screenshot|screen|"
    r"search|browse|browser|web|url|link|website|file|files|folder|"
    r"document|pdf|lookup|look up|news|latest|current|recent|today|read)\b"
)


def route_model(text: str, cfg) -> str:
    value = text or ""
    if len(value.split()) >= MIN_COMPLEX_WORDS or COMPLEX_PATTERN.search(value):
        return cfg.main_model
    return cfg.cheap_model
