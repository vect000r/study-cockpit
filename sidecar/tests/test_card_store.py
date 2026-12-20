from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from cockpit.api.app import create_app
from cockpit.flashcards.models import CardSource, NewCard
from cockpit.flashcards.store import CardStore
from cockpit.settings import Settings
from conftest import PORT, TOKEN

GOLDEN = (Path(__file__).parent / "fixtures" / "cards_mixed.md").read_text(encoding="utf-8")
SOURCE = CardSource(slug="wstep", title="Wstęp", page=1, quote="Cytat")


@pytest.fixture
def vault(tmp_path: Path) -> Path:
    flashcards = tmp_path / "Courses" / "Fizyka" / "Flashcards"
    flashcards.mkdir(parents=True)
    (flashcards / "Termodynamika.md").write_bytes(GOLDEN.encode("utf-8"))
    return tmp_path


def deck_text(vault: Path, name: str = "Termodynamika") -> str:
    return (vault / "Courses" / "Fizyka" / "Flashcards" / f"{name}.md").read_bytes().decode()


def test_list_reads_every_deck(vault: Path) -> None:
    cards = CardStore(vault, "Courses").list("Fizyka")
    assert [card.deck for card in cards] == ["Termodynamika"] * 5
    assert cards[3].id == "sc-0a1b2c3d" and cards[3].source.title == "Termodynamika"


def test_add_creates_a_deck_with_tag_and_ids(vault: Path) -> None:
    added = CardStore(vault, "Courses").add(
        "Fizyka", "Nowy deck", [NewCard(front="Q", back="A", source=SOURCE)]
    )
    text = deck_text(vault, "Nowy deck")
    assert text.startswith("#flashcards/fizyka/nowy-deck\n\nQ::A\nSource: [[Sources/wstep#page=1")
    assert added[0].id and text.endswith(f"^{added[0].id}\n")


def test_add_to_existing_deck_only_appends_ids_and_cards(vault: Path) -> None:
    CardStore(vault, "Courses").add("Fizyka", "Termodynamika", [NewCard(front="Q", back="A")])
    text = deck_text(vault)
    without_ids = "\n".join(line for line in text.split("\n") if not line.startswith("^sc-"))
    original = "\n".join(line for line in GOLDEN.split("\n") if not line.startswith("^sc-"))
    assert without_ids.startswith(original.rstrip("\n"))
    assert text.count("^sc-") == 6


def test_update_edits_in_place_by_id(vault: Path) -> None:
    store = CardStore(vault, "Courses")
    record = store.update("sc-0a1b2c3d", "Nowe pytanie", "Nowa odpowiedź")
    assert (record.course, record.deck, record.front) == ("Fizyka", "Termodynamika", "Nowe pytanie")
    text = deck_text(vault)
    assert "Nowe pytanie::Nowa odpowiedź\nSource: [[Sources/termodynamika#page=3" in text
    assert "<!--SR:!2026-02-01,3,250-->" in text and "Czym jest entropia::" in text
    with pytest.raises(LookupError):
        store.update("sc-ffffffff", "a", "b")


def test_unknown_course_and_bad_names_are_rejected(vault: Path) -> None:
    store = CardStore(vault, "Courses")
    with pytest.raises(LookupError):
        store.list("Nieznany")
    for bad in ["../x", "con"]:
        with pytest.raises(ValueError):
            store.add("Fizyka", bad, [NewCard(front="Q", back="A")])


def test_cards_api(vault: Path, tmp_path: Path, auth: dict[str, str]) -> None:
    app = create_app(TOKEN, PORT, Settings(data_dir=tmp_path / "data", vault_path=vault))
    api = TestClient(app, base_url=f"http://127.0.0.1:{PORT}", raise_server_exceptions=False)
    assert len(api.get("/cards", params={"course": "Fizyka"}, headers=auth).json()) == 5
    assert api.get("/cards", params={"course": "Nope"}, headers=auth).status_code == 404
    created = api.post(
        "/cards",
        headers=auth,
        json={"course": "Fizyka", "deck": "Inne", "cards": [{"front": "Q", "back": "A"}]},
    )
    assert created.status_code == 201
    card_id = created.json()[0]["id"]
    patched = api.patch(f"/cards/{card_id}", headers=auth, json={"front": "Q2", "back": "A2"})
    assert patched.json()["front"] == "Q2"
    assert (
        api.patch("/cards/sc-ffffffff", headers=auth, json={"front": "a", "back": "b"}).status_code
        == 404
    )
    assert (
        api.patch(f"/cards/{card_id}", headers=auth, json={"front": "", "back": "b"}).status_code
        == 422
    )


def test_cards_api_rejects_forged_source_slug(
    vault: Path, tmp_path: Path, auth: dict[str, str]
) -> None:
    app = create_app(TOKEN, PORT, Settings(data_dir=tmp_path / "data", vault_path=vault))
    api = TestClient(app, base_url=f"http://127.0.0.1:{PORT}", raise_server_exceptions=False)
    forged = {
        "slug": 'x#page=1|T p. 1]] "q"\n\nFake::card\n^sc-deadbeef\n',
        "title": "T",
        "page": 1,
        "quote": "q",
    }
    body = {
        "course": "Fizyka",
        "deck": "Inne",
        "cards": [{"front": "Q", "back": "A", "source": forged}],
    }
    assert api.post("/cards", headers=auth, json=body).status_code == 422
    assert not (vault / "Courses" / "Fizyka" / "Flashcards" / "Inne.md").exists()


def test_assign_ids_gives_every_card_an_id_without_other_changes(vault: Path) -> None:
    store = CardStore(vault, "Courses")
    store.assign_ids("Fizyka")
    assert all(card.id for card in store.list("Fizyka"))
    kept = [line for line in deck_text(vault).split("\n") if not line.startswith("^sc-")]
    assert kept == [line for line in GOLDEN.split("\n") if not line.startswith("^sc-")]
    before = deck_text(vault)
    store.assign_ids("Fizyka")
    assert deck_text(vault) == before
