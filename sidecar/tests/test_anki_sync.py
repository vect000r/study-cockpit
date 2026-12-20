import json
from datetime import UTC, datetime
from pathlib import Path

import httpx
import pytest
import respx

from cockpit.anki.connect import ANKI_URL, AnkiConnect, AnkiError
from cockpit.anki.model import MODEL_NAME, deck_name, note_fields, stable_id
from cockpit.anki.sync import (
    Desired,
    Existing,
    desired_notes,
    load_state,
    plan_sync,
    record_sync,
    run_sync,
)
from cockpit.flashcards.models import CardRecord, CardSource


def card(card_id: str | None, front: str = "Q", back: str = "A", source=None) -> CardRecord:
    return CardRecord(
        id=card_id, course="Fizyka", deck="Deck", front=front, back=back, source=source
    )


def test_fields_escape_html_and_keep_line_breaks() -> None:
    source = CardSource(slug="s", title="A <b>", page=4, quote='x & "y"')
    fields = note_fields(card("sc-00000001", "1 < 2\nnext", "<script>", source))
    assert fields["Front"] == "1 &lt; 2<br>next"
    assert fields["Back"] == "&lt;script&gt;"
    assert fields["Source"] == "A &lt;b&gt; p. 4: &quot;x &amp; &quot;y&quot;&quot;"
    assert fields["CockpitId"] == "sc-00000001"


def test_deck_name_and_stable_ids() -> None:
    assert deck_name("Fizyka: ::x", "Deck") == "Study Cockpit::Fizyka: :x::Deck"
    assert stable_id("a") == stable_id("a") != stable_id("b")


def test_plan_sync_adds_updates_keeps_and_reports_orphans() -> None:
    desired = desired_notes(
        "Fizyka", [card("sc-1", "same"), card("sc-2", "new"), card("sc-3"), card(None)]
    )
    existing = {
        "sc-1": Existing(10, desired[0].fields, True),
        "sc-2": Existing(11, {**desired[1].fields, "Front": "old"}, True),
        "sc-9": Existing(12, {}, True),
        "sc-8": Existing(13, {}, False),
    }
    plan = plan_sync(desired, existing)
    assert [n.id for n in plan.to_add] == ["sc-3"]
    assert [(i, n.id) for i, n in plan.to_update] == [(11, "sc-2")]
    assert plan.unchanged == 1 and plan.orphans == ["sc-9"]
    assert Desired("sc-3", plan.to_add[0].deck, plan.to_add[0].fields) == plan.to_add[0]


def info(note_id: int, fields: dict[str, str], cards: list[int] | None = None) -> dict:
    return {
        "noteId": note_id,
        "fields": {k: {"value": v, "order": 0} for k, v in fields.items()},
        "cards": cards or [],
    }


class FakeAnki:
    def __init__(
        self, notes: dict[int, dict[str, str]], course_ids: list[int], reject_adds: bool = False
    ) -> None:
        self.notes, self.course_ids, self.calls = notes, course_ids, []
        self.reject_adds = reject_adds
        self.card_decks: dict[int, str] = {}

    def __call__(self, request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        action, params = body["action"], body["params"]
        self.calls.append((action, params))
        result: object = None
        if action == "version":
            result = 6
        elif action in ("deckNames", "modelNames"):
            result = []
        elif action == "findNotes":
            result = self.course_ids if params["query"].startswith("deck:") else list(self.notes)
        elif action == "notesInfo":
            result = [info(i, self.notes[i], [i + 1000]) for i in params["notes"]]
        elif action == "cardsInfo":
            result = [
                {"cardId": c, "deckName": self.card_decks.get(c, "Study Cockpit::Fizyka::Deck")}
                for c in params["cards"]
            ]
        elif action == "addNotes":
            result = [None if self.reject_adds else 100 + n for n, _ in enumerate(params["notes"])]
        return httpx.Response(200, json={"result": result, "error": None})

    def actions(self, name: str) -> list[dict]:
        return [params for action, params in self.calls if action == name]


@respx.mock
def test_first_sync_adds_everything_then_edit_updates_one_and_orphan_is_reported() -> None:
    cards = [card("sc-1", "Q1"), card("sc-2", "Q2")]
    first = FakeAnki({}, [])
    respx.post(ANKI_URL).mock(side_effect=first)
    report = run_sync(AnkiConnect(), "Fizyka", cards)
    assert (report.added, report.updated, report.unchanged, report.orphans) == (2, 0, 0, [])
    assert first.actions("createModel")[0]["modelName"] == MODEL_NAME
    assert first.actions("createDeck") == [{"deck": "Study Cockpit::Fizyka::Deck"}]
    assert len(first.actions("addNotes")[0]["notes"]) == 2

    stored = {
        1: note_fields(cards[0]),
        2: {**note_fields(cards[1]), "Front": "stale"},
        3: {**note_fields(card("sc-3")), "CockpitId": "sc-3"},
    }
    second = FakeAnki(stored, [1, 2, 3])
    respx.post(ANKI_URL).mock(side_effect=second)
    report = run_sync(AnkiConnect(), "Fizyka", cards)
    assert (report.added, report.updated, report.unchanged) == (0, 1, 1)
    assert report.orphans == ["sc-3"] and report.errors == []
    assert second.actions("updateNoteFields")[0]["note"]["id"] == 2
    assert not second.actions("addNotes") and not any(a == "deleteNotes" for a, _ in second.calls)


@respx.mock
def test_failed_add_is_reported_as_error() -> None:
    respx.post(ANKI_URL).mock(side_effect=FakeAnki({}, [], reject_adds=True))
    report = run_sync(AnkiConnect(), "Fizyka", [card("sc-1")])
    assert report.added == 0 and report.errors == ["add_failed:sc-1"]


def test_sync_time_is_stored_per_course(tmp_path: Path) -> None:
    record_sync(tmp_path / "data", "Fizyka", datetime(2026, 1, 2, 3, 4, 5, tzinfo=UTC))
    record_sync(tmp_path / "data", "Chemia", datetime(2026, 1, 3, tzinfo=UTC))
    assert load_state(tmp_path / "data") == {
        "Fizyka": "2026-01-02T03:04:05+00:00",
        "Chemia": "2026-01-03T00:00:00+00:00",
    }


@respx.mock
def test_card_moved_to_another_deck_is_moved_in_anki() -> None:
    cards = [card("sc-1", "Q1"), card("sc-2", "Q2")]
    stored = {1: note_fields(cards[0]), 2: note_fields(cards[1])}
    fake = FakeAnki(stored, [1, 2])
    fake.card_decks = {1001: "Study Cockpit::Fizyka::Old"}
    respx.post(ANKI_URL).mock(side_effect=fake)
    report = run_sync(AnkiConnect(), "Fizyka", cards)
    assert report.moved == 1 and report.unchanged == 2 and report.errors == []
    assert fake.actions("changeDeck") == [{"cards": [1001], "deck": "Study Cockpit::Fizyka::Deck"}]


@respx.mock
def test_malformed_notes_info_is_a_bad_response() -> None:
    def answer(request: httpx.Request) -> httpx.Response:
        action = json.loads(request.content)["action"]
        result = {"version": 6, "notesInfo": [{"noteId": 1}], "findNotes": [1]}.get(action, [])
        return httpx.Response(200, json={"result": result, "error": None})

    respx.post(ANKI_URL).mock(side_effect=answer)
    with pytest.raises(AnkiError) as raised:
        run_sync(AnkiConnect(), "Fizyka", [card("sc-1")])
    assert raised.value.code == "anki_bad_response"


@pytest.mark.parametrize("content", ["{broken", "[1, 2]", '{"Fizyka": 5}'])
def test_corrupt_sync_state_is_ignored_and_replaced(tmp_path: Path, content: str) -> None:
    (tmp_path / "anki_sync.json").write_text(content, encoding="utf-8")
    assert load_state(tmp_path) == {}
    record_sync(tmp_path, "Fizyka", datetime(2026, 1, 2, tzinfo=UTC))
    assert list(load_state(tmp_path)) == ["Fizyka"]
