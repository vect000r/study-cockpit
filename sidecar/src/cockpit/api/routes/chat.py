import asyncio
import json
from collections.abc import AsyncIterator

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import StreamingResponse
from starlette.background import BackgroundTask

from cockpit.api.routes.courses import vault_of
from cockpit.chat.models import ChatRequest
from cockpit.chat.service import ChatBusy, ChatService, UnknownChat

router = APIRouter()


def frame(event: str, data: dict) -> str:
    return f"event: {event}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"


@router.post("/chat")
async def chat(body: ChatRequest, request: Request) -> StreamingResponse:
    vault_of(request)
    service: ChatService = request.app.state.chat
    try:
        turn = service.begin(body)
    except ChatBusy as error:
        raise HTTPException(status_code=409, detail="A turn is already running") from error
    except UnknownChat as error:
        raise HTTPException(status_code=404, detail="Unknown chat") from error
    except ValueError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error

    async def events() -> AsyncIterator[str]:
        async for event, data in service.stream(turn):
            yield frame(event, data)

    return StreamingResponse(
        events(), media_type="text/event-stream", background=BackgroundTask(service.release, turn)
    )


@router.post("/chat/{chat_id}/cancel", status_code=202)
async def cancel(chat_id: str, request: Request) -> dict[str, bool]:
    service: ChatService = request.app.state.chat
    if not await asyncio.to_thread(service.cancel, chat_id):
        raise HTTPException(status_code=404, detail="No running turn")
    return {"cancelled": True}
