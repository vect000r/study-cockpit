from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import JSONResponse, Response
from pydantic import BaseModel

from cockpit.api.routes.courses import vault_of
from cockpit.chat.state import ChatStore
from cockpit.flashcards.generate import (
    Edited,
    Generated,
    GenerateRequest,
    GenerationError,
    Rejected,
    accept_card,
    normal_front,
)
from cockpit.flashcards.material import ChunkSource, gather, generate
from cockpit.flashcards.models import CardRecord, NewCard
from cockpit.flashcards.store import CardStore
from cockpit.llm.backend import ChatBackend
from cockpit.vault.paths import safe_join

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


class AcceptCards(BaseModel):
    course: str
    deck: str
    proposals: list[Edited]


class Accepted(BaseModel):
    added: list[CardRecord]
    rejected: list[Rejected]


FAILURE_STATUS = {"rate_limited": 429, "no_material": 422}


def backend_of(request: Request) -> ChatBackend:
    return request.app.state.backend_factory()


def chunks_of(request: Request) -> ChunkSource:
    override = getattr(request.app.state, "card_chunks", None)
    if override is not None:
        return override
    store, _, _ = request.app.state.index.open()
    return ChunkSource(store)


def transcript_of(request: Request, chat_id: str | None) -> str | None:
    if chat_id is None:
        return None
    record = ChatStore(request.app.state.settings.data_dir).get(chat_id)
    if record is None:
        return None
    vault, _ = vault_of(request)
    try:
        return safe_join(vault, record.transcript).read_text(encoding="utf-8")
    except (OSError, ValueError):
        return None


@router.post("/cards/generate", response_model=Generated)
async def generate_cards(body: GenerateRequest, request: Request) -> Response:
    store = store_of(request)
    try:
        known = {normal_front(card.front) for card in store.list(body.course)}
    except LookupError as error:
        raise HTTPException(status_code=404, detail="Unknown course") from error
    except ValueError as error:
        raise HTTPException(status_code=422, detail="Invalid course") from error
    chunks = chunks_of(request)
    try:
        transcript = transcript_of(request, body.origin.chat_id)
        material, tools = gather(chunks, body, transcript)
        return await generate(backend_of(request), body, material, tools, chunks, known)
    except GenerationError as error:
        status = FAILURE_STATUS.get(error.code, 502)
        return JSONResponse({"error": {"code": error.code}}, status_code=status)


@router.post("/cards/accept", status_code=201)
def accept_cards(body: AcceptCards, request: Request) -> Accepted:
    store = store_of(request)
    source = chunks_of(request)
    chunks = source.by_ids(item.chunk_id for item in body.proposals)
    documents = {doc: source.document(doc) for doc in {c.doc_id for c in chunks.values()}}
    cards: list[NewCard] = []
    rejected: list[Rejected] = []
    for item in body.proposals:
        card, failure = accept_card(item, chunks, body.course, documents)
        if card is not None:
            cards.append(card)
        if failure is not None:
            rejected.append(failure)
    try:
        store.course_dir(body.course)
        added = store.add(body.course, body.deck, cards) if cards else []
    except LookupError as error:
        raise HTTPException(status_code=404, detail="Unknown course") from error
    except ValueError as error:
        raise HTTPException(status_code=422, detail="Invalid card or deck") from error
    return Accepted(added=added, rejected=rejected)
