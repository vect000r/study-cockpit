import hashlib
import html
from typing import Any

from cockpit.flashcards.models import CardRecord

MODEL_NAME = "Study Cockpit Basic"
FIELDS = ["Front", "Back", "Source", "CockpitId"]
DECK_ROOT = "Study Cockpit"
CSS = (
    ".card { font-family: sans-serif; font-size: 18px; } .source { font-size: 12px; color: #666; }"
)
FRONT_TEMPLATE = "{{Front}}"
BACK_TEMPLATE = '{{FrontSide}}<hr id="answer">{{Back}}<div class="source">{{Source}}</div>'


def stable_id(text: str) -> int:
    return int(hashlib.sha256(text.encode("utf-8")).hexdigest()[:8], 16) % (1 << 30) + (1 << 30)


def model_definition() -> dict[str, Any]:
    return {
        "modelName": MODEL_NAME,
        "inOrderFields": FIELDS,
        "css": CSS,
        "isCloze": False,
        "cardTemplates": [{"Name": "Card 1", "Front": FRONT_TEMPLATE, "Back": BACK_TEMPLATE}],
    }


def deck_name(course_title: str, deck: str) -> str:
    return f"{DECK_ROOT}::{course_title.replace('::', ':')}::{deck.replace('::', ':')}"


def html_text(text: str) -> str:
    return html.escape(text).replace("\n", "<br>")


def note_fields(card: CardRecord) -> dict[str, str]:
    source = ""
    if card.source:
        source = html.escape(f'{card.source.title} p. {card.source.page}: "{card.source.quote}"')
    return {
        "Front": html_text(card.front),
        "Back": html_text(card.back),
        "Source": source,
        "CockpitId": card.id or "",
    }
