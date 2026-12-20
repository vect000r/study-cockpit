import json

import httpx
import pytest
import respx

from cockpit.anki.connect import ANKI_URL, AnkiConnect, AnkiError


@respx.mock
def test_request_shape_and_result() -> None:
    route = respx.post(ANKI_URL).respond(json={"result": ["Default"], "error": None})
    assert AnkiConnect().deck_names() == ["Default"]
    sent = json.loads(route.calls[0].request.content)
    assert sent == {"action": "deckNames", "version": 6, "params": {}}


@respx.mock
def test_params_are_sent_for_updates() -> None:
    route = respx.post(ANKI_URL).respond(json={"result": None, "error": None})
    AnkiConnect().update_note_fields(7, {"Front": "x"})
    sent = json.loads(route.calls[0].request.content)
    assert sent["action"] == "updateNoteFields"
    assert sent["params"] == {"note": {"id": 7, "fields": {"Front": "x"}}}


@respx.mock
def test_notes_info_with_no_ids_makes_no_request() -> None:
    route = respx.post(ANKI_URL).respond(json={"result": [], "error": None})
    assert AnkiConnect().notes_info([]) == []
    assert not route.called


@pytest.mark.parametrize(
    ("effect", "code"),
    [
        (httpx.ConnectError("refused"), "anki_unreachable"),
        (httpx.ReadTimeout("slow"), "anki_unreachable"),
        (httpx.Response(200, text="not json"), "anki_bad_response"),
        (httpx.Response(500, json={"result": None, "error": None}), "anki_bad_response"),
        (httpx.Response(200, json={"unexpected": 1}), "anki_bad_response"),
        (httpx.Response(200, json={"result": None, "error": "boom"}), "anki_rejected"),
    ],
)
@respx.mock
def test_errors_map_to_short_codes(effect: object, code: str) -> None:
    respx.post(ANKI_URL).mock(side_effect=effect)
    with pytest.raises(AnkiError) as caught:
        AnkiConnect().version()
    assert caught.value.code == code


def test_only_the_local_ankiconnect_address_is_used() -> None:
    assert ANKI_URL == "http://127.0.0.1:8765"
