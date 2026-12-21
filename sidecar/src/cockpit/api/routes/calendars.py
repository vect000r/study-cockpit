from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel

from cockpit import secrets
from cockpit.api.routes.deadlines import failure
from cockpit.integrations.gcal.external import ExternalCalendars
from cockpit.integrations.gcal.tokens import GoogleError

router = APIRouter()


class CalendarItem(BaseModel):
    id: str
    summary: str
    color: str | None
    primary: bool
    selected: bool


class Selection(BaseModel):
    ids: list[str]


def external_of(request: Request) -> ExternalCalendars:
    return request.app.state.external


@router.get("/calendars")
async def list_calendars(request: Request) -> list[CalendarItem]:
    try:
        return [CalendarItem(**entry) for entry in await external_of(request).entries()]
    except GoogleError as error:
        raise failure(error) from None
    except secrets.SecretsUnavailable:
        raise HTTPException(status_code=503, detail="keychain_unavailable") from None


@router.put("/calendars/selection")
async def write_selection(body: Selection, request: Request) -> list[CalendarItem]:
    try:
        return [CalendarItem(**entry) for entry in await external_of(request).select(body.ids)]
    except ValueError:
        raise HTTPException(status_code=422, detail="unknown_calendar") from None
    except GoogleError as error:
        raise failure(error) from None
    except secrets.SecretsUnavailable:
        raise HTTPException(status_code=503, detail="keychain_unavailable") from None
