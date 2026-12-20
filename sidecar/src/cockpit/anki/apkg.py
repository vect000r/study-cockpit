from pathlib import Path

import genanki

from cockpit.anki.model import (
    BACK_TEMPLATE,
    CSS,
    FIELDS,
    FRONT_TEMPLATE,
    MODEL_NAME,
    deck_name,
    note_fields,
    stable_id,
)
from cockpit.flashcards.models import CardRecord


def build_package(course_title: str, cards: list[CardRecord], path: Path) -> int:
    model = genanki.Model(
        stable_id(MODEL_NAME),
        MODEL_NAME,
        fields=[{"name": name} for name in FIELDS],
        templates=[{"name": "Card 1", "qfmt": FRONT_TEMPLATE, "afmt": BACK_TEMPLATE}],
        css=CSS,
    )
    decks: dict[str, genanki.Deck] = {}
    count = 0
    for card in cards:
        if not card.id:
            continue
        name = deck_name(course_title, card.deck)
        deck = decks.setdefault(name, genanki.Deck(stable_id(name), name))
        fields = note_fields(card)
        deck.add_note(genanki.Note(model=model, fields=[fields[n] for n in FIELDS], guid=card.id))
        count += 1
    genanki.Package(list(decks.values())).write_to_file(str(path))
    return count
