from pathlib import Path

import pytest
from hypothesis import given
from hypothesis import strategies as st
from pydantic import ValidationError

from cockpit.flashcards.format import Document
from cockpit.flashcards.models import CardSource, NewCard

GOLDEN = (Path(__file__).parent / "fixtures" / "cards_mixed.md").read_text(encoding="utf-8")
SOURCE = CardSource(slug="fizyka-1", title="Wstęp", page=2, quote="Energia  płynie\ndalej")
LINE_PARTS = ["a::b", "?", "??", "text", "", "  ", "<!--SR:!2026-01-01,1,250-->", "^sc-0a1b2c3d"]


def changed_lines(before: str, after: str) -> list[str]:
    old = before.split("\n")
    return [line for line in after.split("\n") if line not in old]


def test_parses_both_syntaxes_and_keeps_everything() -> None:
    document = Document(GOLDEN)
    fronts = [card.front for card in document.cards]
    assert fronts == [
        "Czym jest entropia",
        "Pierwsza zasada",
        "  odd   spacing  ",
        "Zapisana karta",
        "Odwrócona",
    ]
    assert document.cards[1].back == "Energia nie ginie.\nZmienia tylko formę."
    assert document.cards[0].back == "Miara nieuporządkowania"
    assert document.cards[3].id == "sc-0a1b2c3d" and document.cards[3].source.page == 3
    assert document.cards[0].id is None
    assert document.text() == GOLDEN


def test_assign_ids_only_appends_id_lines() -> None:
    document = Document(GOLDEN)
    document.assign_ids()
    assert all(card.id for card in document.cards)
    assert document.text().count("^sc-") == 5
    kept = [line for line in document.text().split("\n") if not line.startswith("^sc-")]
    original = [line for line in GOLDEN.split("\n") if not line.startswith("^sc-")]
    assert kept == original
    assert Document(document.text()).ids() == document.ids()


def test_replace_changes_only_the_card_body() -> None:
    document = Document(GOLDEN)
    document.replace(document.cards[0], "Czym jest entropia?", "Miara chaosu")
    assert changed_lines(GOLDEN, document.text()) == [
        "Czym jest entropia?::Miara chaosu <!--SR:!2026-01-10,4,270-->"
    ]
    document.replace(document.cards[1], "Pierwsza zasada", "Energia\nzachowana")
    assert "Energia\nzachowana\n<!--SR:!2026-02-01,3,250-->" in document.text()


def test_single_line_card_turns_multiline_when_text_needs_it() -> None:
    document = Document(GOLDEN)
    document.replace(document.cards[0], "Entropia", "Linia 1\nLinia 2")
    assert "Entropia\n?\nLinia 1\nLinia 2\n" in document.text()


def test_append_writes_tag_card_source_and_id() -> None:
    document = Document("")
    added = document.append(
        [
            NewCard(front="Q1", back="A1", source=SOURCE),
            NewCard(front="Q2\nmore", back="A2"),
        ],
        "#flashcards/fizyka/wstep",
    )
    assert document.text().startswith("#flashcards/fizyka/wstep\n\nQ1::A1\nSource: [[Sources/")
    assert 'Wstęp p. 2]] "Energia płynie dalej"\n^' + added[0] in document.text()
    assert "Q2\nmore\n?\nA2\n^" + added[1] in document.text()
    assert [card.id for card in Document(document.text()).cards] == added


def test_append_keeps_existing_text_byte_identical() -> None:
    document = Document(GOLDEN.rstrip("\n"))
    document.append([NewCard(front="Q", back="A")], "#flashcards/x/y")
    assert document.text().startswith(GOLDEN.rstrip("\n") + "\n\nQ::A\n^sc-")


def test_crlf_files_keep_their_line_endings() -> None:
    text = GOLDEN.replace("\n", "\r\n")
    document = Document(text)
    document.assign_ids()
    document.append([NewCard(front="Q", back="A")], "#flashcards/x/y")
    assert document.text().count("\n") == document.text().count("\r\n")
    assert document.text().startswith(text.split("<!--SR:!2026-01-10")[0])


@pytest.mark.parametrize("bad", ["", "  ", "a\n\nb", "a\n?\nb", "Source: x", "^sc-0a1b2c3d"])
def test_unrepresentable_text_is_rejected(bad: str) -> None:
    with pytest.raises(ValueError):
        Document("").append([NewCard(front=bad, back="A")], "#flashcards/x/y")


@pytest.mark.parametrize("slug", ["a\nb", "a b", "a#b", "a|b", "a]b", "a[b", ""])
def test_source_slug_cannot_forge_lines(slug: str) -> None:
    with pytest.raises(ValidationError):
        CardSource(slug=slug, title="T", page=1, quote="q")


@pytest.mark.parametrize("title", ["a|b", "a]]b", "[a", ""])
def test_source_title_cannot_break_the_link(title: str) -> None:
    with pytest.raises(ValidationError):
        CardSource(slug="s", title=title, page=1, quote="q")


@given(st.lists(st.sampled_from(LINE_PARTS), max_size=14), st.sampled_from(["\n", "\r\n"]))
def test_parse_then_write_is_identity(parts: list[str], newline: str) -> None:
    text = newline.join(parts) + (newline if parts else "")
    assert Document(text).text() == text
