import json
import os
import tempfile
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

from pydantic import BaseModel

from cockpit.anki.connect import AnkiConnect, AnkiError
from cockpit.anki.model import DECK_ROOT, MODEL_NAME, deck_name, model_definition, note_fields
from cockpit.flashcards.models import CardRecord

SYNC_STATE = "anki_sync.json"


class SyncReport(BaseModel):
    added: int = 0
    updated: int = 0
    unchanged: int = 0
    moved: int = 0
    orphans: list[str] = []
    errors: list[str] = []
    synced_at: str | None = None


@dataclass(frozen=True)
class Desired:
    id: str
    deck: str
    fields: dict[str, str]


@dataclass(frozen=True)
class Existing:
    note_id: int
    fields: dict[str, str]
    in_course: bool
    deck: str | None = None
    cards: tuple[int, ...] = ()


@dataclass(frozen=True)
class SyncPlan:
    to_add: list[Desired]
    to_update: list[tuple[int, Desired]]
    to_move: list[tuple[str, tuple[int, ...], str]]
    unchanged: int
    orphans: list[str]


def desired_notes(course_title: str, cards: list[CardRecord]) -> list[Desired]:
    return [
        Desired(card.id, deck_name(course_title, card.deck), note_fields(card))
        for card in cards
        if card.id
    ]


def plan_sync(desired: list[Desired], existing: dict[str, Existing]) -> SyncPlan:
    to_add, to_update, to_move, unchanged = [], [], [], 0
    for note in desired:
        found = existing.get(note.id)
        if found is None:
            to_add.append(note)
            continue
        if found.deck is not None and found.cards and found.deck != note.deck:
            to_move.append((note.id, found.cards, note.deck))
        if found.fields == note.fields:
            unchanged += 1
        else:
            to_update.append((found.note_id, note))
    wanted = {note.id for note in desired}
    orphans = sorted(id for id, found in existing.items() if found.in_course and id not in wanted)
    return SyncPlan(to_add, to_update, to_move, unchanged, orphans)


def anki_quote(text: str) -> str:
    escaped = "".join("\\" + ch if ch in '\\"*_' else ch for ch in text)
    return f'"{escaped}"'


def load_existing(anki: AnkiConnect, course_title: str) -> dict[str, Existing]:
    course_query = f"deck:{anki_quote(f'{DECK_ROOT}::{course_title.replace("::", ":")}')}"
    in_course = set(anki.find_notes(course_query))
    infos = anki.notes_info(anki.find_notes(f"note:{anki_quote(MODEL_NAME)}"))
    try:
        decks = deck_of_cards(anki, [card for info in infos for card in info.get("cards", [])])
        result: dict[str, Existing] = {}
        for info in infos:
            fields = {name: value["value"] for name, value in info["fields"].items()}
            if fields.get("CockpitId"):
                cards = tuple(info.get("cards", []))
                deck = decks.get(cards[0]) if cards else None
                result[fields["CockpitId"]] = Existing(
                    info["noteId"], fields, info["noteId"] in in_course, deck, cards
                )
    except (KeyError, TypeError, AttributeError) as error:
        raise AnkiError("anki_bad_response") from error
    return result


def deck_of_cards(anki: AnkiConnect, card_ids: list[int]) -> dict[int, str]:
    return {item["cardId"]: item["deckName"] for item in anki.cards_info(card_ids)}


def run_sync(anki: AnkiConnect, course_title: str, cards: list[CardRecord]) -> SyncReport:
    anki.version()
    if MODEL_NAME not in anki.model_names():
        anki.create_model(model_definition())
    desired = desired_notes(course_title, cards)
    known_decks = set(anki.deck_names())
    for name in sorted({note.deck for note in desired} - known_decks):
        anki.create_deck(name)
    plan = plan_sync(desired, load_existing(anki, course_title))
    report = SyncReport(unchanged=plan.unchanged, orphans=plan.orphans)
    if plan.to_add:
        payload = [
            {
                "deckName": n.deck,
                "modelName": MODEL_NAME,
                "fields": n.fields,
                "tags": [],
                "options": {"allowDuplicate": True},
            }
            for n in plan.to_add
        ]
        for note, note_id in zip(plan.to_add, anki.add_notes(payload), strict=True):
            if note_id is None:
                report.errors.append(f"add_failed:{note.id}")
            else:
                report.added += 1
    for note_id, note in plan.to_update:
        try:
            anki.update_note_fields(note_id, note.fields)
            report.updated += 1
        except AnkiError as error:
            if error.code == "anki_unreachable":
                raise
            report.errors.append(f"update_failed:{note.id}")
    for card_id, card_ids, deck in plan.to_move:
        try:
            anki.change_deck(list(card_ids), deck)
            report.moved += 1
        except AnkiError as error:
            if error.code == "anki_unreachable":
                raise
            report.errors.append(f"move_failed:{card_id}")
    return report


def load_state(data_dir: Path) -> dict[str, str]:
    path = data_dir / SYNC_STATE
    try:
        state = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    if not isinstance(state, dict):
        return {}
    return {key: value for key, value in state.items() if isinstance(value, str)}


def record_sync(data_dir: Path, course: str, when: datetime | None = None) -> str:
    stamp = (when or datetime.now(UTC)).isoformat(timespec="seconds")
    state = {**load_state(data_dir), course: stamp}
    data_dir.mkdir(parents=True, exist_ok=True)
    handle, temp_name = tempfile.mkstemp(dir=data_dir, suffix=".tmp")
    with os.fdopen(handle, "w", encoding="utf-8") as stream:
        json.dump(state, stream, ensure_ascii=False, indent=2)
        stream.flush()
        os.fsync(stream.fileno())
    os.replace(temp_name, data_dir / SYNC_STATE)
    return stamp
