import asyncio

import pytest

from chunk_fixtures import make_chunk
from cockpit.flashcards.generate import (
    Draft,
    Edited,
    GenerationError,
    accept_card,
    draft_cards,
    extract_items,
    normal_front,
    verify,
)
from cockpit.llm.backend import ErrorEvent, Final, TextDelta
from cockpit.llm.prompts import card_prompt

QUOTE = "Heat flows from hot bodies to cold ones"
DOCUMENTS = {"d": ("physics", "Physics")}


class SequenceBackend:
    def __init__(self, *replies) -> None:
        self.replies = list(replies)
        self.calls: list[tuple] = []

    async def start(self, prompt, scope, session_id):
        self.calls.append((prompt, scope, session_id))
        reply = self.replies.pop(0)
        if isinstance(reply, ErrorEvent):
            yield reply
            return
        yield TextDelta(text="x")
        yield Final(text=reply)

    def cancel(self) -> None:
        pass


def draft(front: str, quote: str = QUOTE, chunk_id: str = "c1") -> Draft:
    return Draft(front=front, back="b", chunk_id=chunk_id, quote=quote)


def test_extract_items_variants() -> None:
    payload = '[{"front": "a", "back": "b"}]'
    assert extract_items(f"```json\n{payload}\n```") == [{"front": "a", "back": "b"}]
    assert extract_items(f"Sure!\n```json\n{payload}\n```\nEnjoy") == [{"front": "a", "back": "b"}]
    assert extract_items(payload) == [{"front": "a", "back": "b"}]
    assert extract_items("```json\n[{broken\n```") is None
    assert extract_items('{"front": "a"}') is None


def test_prompt_mentions_search_only_without_chunk_ids() -> None:
    assert "mcp__cockpit__search" in card_prompt("basic", 3, "text", True)
    assert "mcp__cockpit__search" not in card_prompt("cloze", 3, "text", False)
    assert "==marks==" in card_prompt("cloze", 3, "text", False)


def test_normal_front_ignores_case_spacing_and_unicode_forms() -> None:
    assert normal_front("Czym  jest SÓL?") == normal_front("czym jest sól?")


def test_verifier_gate_splits_valid_from_rejected_with_pages() -> None:
    chunks = {"c1": make_chunk("c1")}
    drafts = [
        draft("ok"),
        draft("invented", "Heat is a kind of magic here"),
        draft("short", "Heat flows"),
        draft("ghost", chunk_id="zz"),
        draft("late", "other way around in an isolated system"),
    ]
    result = verify(drafts, chunks, "Physics", DOCUMENTS, set())
    assert [item.front for item in result.proposals] == ["ok", "late"]
    assert [item.page for item in result.proposals] == [3, 4]
    assert result.proposals[0].slug == "physics"
    assert [(item.front, item.reason) for item in result.rejected] == [
        ("invented", "not_found"),
        ("short", "too_short"),
        ("ghost", "unknown_chunk"),
    ]


def test_other_course_chunk_is_out_of_scope() -> None:
    result = verify([draft("x")], {"c1": make_chunk("c1")}, "Chemistry", DOCUMENTS, set())
    assert result.proposals == [] and result.rejected[0].reason == "out_of_scope"


def test_duplicates_are_flagged_against_known_fronts_and_each_other() -> None:
    drafts = [draft("Czym jest  SÓL?"), draft("czym jest sól?"), draft("Nowe")]
    known = {normal_front("nowe")}
    result = verify(drafts, {"c1": make_chunk("c1")}, "Physics", DOCUMENTS, known)
    assert [item.duplicate for item in result.proposals] == [False, True, True]


def test_accept_card_reverifies_an_edited_quote_and_relocates_the_page() -> None:
    chunks = {"c1": make_chunk("c1")}
    edited = Edited(
        front="q",
        back="a",
        chunk_id="c1",
        quote="in an isolated system",
        page=3,
    )
    card, failure = accept_card(edited, chunks, "Physics", DOCUMENTS)
    assert (
        failure is None and card.source.page == 4 and card.source.quote == "in an isolated system"
    )
    bad = edited.model_copy(update={"quote": "Heat never flows anywhere"})
    card, failure = accept_card(bad, chunks, "Physics", DOCUMENTS)
    assert card is None and failure.reason == "not_found"


def test_one_repair_attempt_then_bad_model_output() -> None:
    good = '```json\n[{"front": "a", "back": "b", "chunk_id": "c1", "quote": "x y z"}]\n```'
    repaired = SequenceBackend("nonsense", good)
    assert len(asyncio.run(draft_cards(repaired, "p", "Physics"))) == 1
    assert len(repaired.calls) == 2 and "nonsense" in repaired.calls[1][0]
    failing = SequenceBackend("nope", "still nope")
    with pytest.raises(GenerationError) as caught:
        asyncio.run(draft_cards(failing, "p", "Physics"))
    assert caught.value.code == "bad_model_output" and len(failing.calls) == 2


def test_backend_error_becomes_a_generation_error() -> None:
    backend = SequenceBackend(ErrorEvent(code="rate_limited"))
    with pytest.raises(GenerationError) as caught:
        asyncio.run(draft_cards(backend, "p", "Physics"))
    assert caught.value.code == "rate_limited"


def test_unusable_document_name_rejects_instead_of_failing() -> None:
    edited = Edited(front="q", back="a", chunk_id="c1", quote="Heat flows from hot bodies")
    card, failure = accept_card(edited, {"c1": make_chunk("c1")}, "Physics", {"d": ("a b", "T")})
    assert card is None and failure.reason == "bad_source"
