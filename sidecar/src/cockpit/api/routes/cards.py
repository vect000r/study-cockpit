from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel

from cockpit.api.routes.courses import vault_of
from cockpit.flashcards.models import CardRecord, NewCard
from cockpit.flashcards.store import CardStore

router = APIRouter()


class AddCards(BaseModel):
    course: str
    deck: str
    cards: list[NewCard]


class EditCard(BaseModel):
    front: str
    back: str


def store_of(request: Request) -> CardStore:
    vault, courses_dir = vault_of(request)
    return CardStore(vault, courses_dir)


@router.get("/cards")
def list_cards(course: str, request: Request) -> list[CardRecord]:
    try:
        return store_of(request).list(course)
    except LookupError as error:
        raise HTTPException(status_code=404, detail="Unknown course") from error
    except ValueError as error:
        raise HTTPException(status_code=422, detail="Invalid course") from error


@router.post("/cards", status_code=201)
def add_cards(body: AddCards, request: Request) -> list[CardRecord]:
    try:
        return store_of(request).add(body.course, body.deck, body.cards)
    except LookupError as error:
        raise HTTPException(status_code=404, detail="Unknown course") from error
    except ValueError as error:
        raise HTTPException(status_code=422, detail="Invalid card or deck") from error


@router.patch("/cards/{card_id}")
def edit_card(card_id: str, body: EditCard, request: Request) -> CardRecord:
    try:
        return store_of(request).update(card_id, body.front, body.back)
    except LookupError as error:
        raise HTTPException(status_code=404, detail="Unknown card") from error
    except ValueError as error:
        raise HTTPException(status_code=422, detail="Invalid card") from error
