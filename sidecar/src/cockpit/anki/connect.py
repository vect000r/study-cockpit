from typing import Any

import httpx

ANKI_URL = "http://127.0.0.1:8765"
API_VERSION = 6
TIMEOUT_SECONDS = 10


class AnkiError(Exception):
    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


class AnkiConnect:
    def __init__(self, client: httpx.Client | None = None) -> None:
        self.client = client or httpx.Client(timeout=TIMEOUT_SECONDS)

    def invoke(self, action: str, **params: Any) -> Any:
        payload = {"action": action, "version": API_VERSION, "params": params}
        try:
            response = self.client.post(ANKI_URL, json=payload)
            body = response.json()
        except httpx.HTTPError as error:
            raise AnkiError("anki_unreachable") from error
        except ValueError as error:
            raise AnkiError("anki_bad_response") from error
        if (
            response.status_code != 200
            or not isinstance(body, dict)
            or set(body) != {"result", "error"}
        ):
            raise AnkiError("anki_bad_response")
        if body["error"] is not None:
            raise AnkiError("anki_rejected")
        return body["result"]

    def version(self) -> int:
        return self.invoke("version")

    def deck_names(self) -> list[str]:
        return self.invoke("deckNames")

    def create_deck(self, name: str) -> None:
        self.invoke("createDeck", deck=name)

    def model_names(self) -> list[str]:
        return self.invoke("modelNames")

    def create_model(self, definition: dict[str, Any]) -> None:
        self.invoke("createModel", **definition)

    def find_notes(self, query: str) -> list[int]:
        return self.invoke("findNotes", query=query)

    def notes_info(self, note_ids: list[int]) -> list[dict[str, Any]]:
        return self.invoke("notesInfo", notes=note_ids) if note_ids else []

    def add_notes(self, notes: list[dict[str, Any]]) -> list[int | None]:
        return self.invoke("addNotes", notes=notes)

    def update_note_fields(self, note_id: int, fields: dict[str, str]) -> None:
        self.invoke("updateNoteFields", note={"id": note_id, "fields": fields})

    def cards_info(self, card_ids: list[int]) -> list[dict[str, Any]]:
        return self.invoke("cardsInfo", cards=card_ids) if card_ids else []

    def change_deck(self, card_ids: list[int], deck: str) -> None:
        self.invoke("changeDeck", cards=card_ids, deck=deck)
