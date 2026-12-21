from urllib.parse import quote

import httpx

from cockpit.integrations.gcal.tokens import GoogleError, GoogleTokens, http_client

BASE = "https://www.googleapis.com/calendar/v3"
PAGE_SIZE = 250
ERRORS = {
    401: "reauthorize",
    403: "scope_missing",
    404: "not_found",
    410: "not_found",
    409: "conflict",
}


def quoted(value: str) -> str:
    return quote(value, safe="")


class CalendarApi:
    def __init__(self, tokens: GoogleTokens) -> None:
        self.tokens = tokens

    async def call(
        self, method: str, path: str, params: dict | None = None, body: dict | None = None
    ) -> dict:
        token = await self.tokens.access_token()
        headers = {"Authorization": f"Bearer {token}"}
        try:
            async with http_client() as http:
                response = await http.request(
                    method, f"{BASE}{path}", params=params, json=body, headers=headers
                )
        except httpx.HTTPError:
            raise GoogleError("network") from None
        if response.status_code >= 400:
            raise GoogleError(ERRORS.get(response.status_code, "google_error"))
        return response.json() if response.content else {}

    async def pages(self, path: str, params: dict) -> list[dict]:
        items: list[dict] = []
        query = {**params, "maxResults": PAGE_SIZE}
        while True:
            body = await self.call("GET", path, query)
            items.extend(body.get("items", []))
            token = body.get("nextPageToken")
            if not token:
                return items
            query["pageToken"] = token

    async def list_calendars(self) -> list[dict]:
        return await self.pages("/users/me/calendarList", {})

    async def get_calendar(self, calendar_id: str) -> dict:
        return await self.call("GET", f"/calendars/{quoted(calendar_id)}")

    async def insert_calendar(self, summary: str, timezone: str | None) -> dict:
        body = {"summary": summary}
        if timezone:
            body["timeZone"] = timezone
        return await self.call("POST", "/calendars", body=body)

    async def list_events(self, calendar_id: str, params: dict) -> list[dict]:
        return await self.pages(f"/calendars/{quoted(calendar_id)}/events", params)

    async def get_event(self, calendar_id: str, event_id: str) -> dict:
        return await self.call("GET", f"/calendars/{quoted(calendar_id)}/events/{quoted(event_id)}")

    async def insert_event(self, calendar_id: str, body: dict) -> dict:
        return await self.call("POST", f"/calendars/{quoted(calendar_id)}/events", body=body)

    async def patch_event(self, calendar_id: str, event_id: str, body: dict) -> dict:
        return await self.call(
            "PATCH", f"/calendars/{quoted(calendar_id)}/events/{quoted(event_id)}", body=body
        )

    async def delete_event(self, calendar_id: str, event_id: str) -> None:
        await self.call("DELETE", f"/calendars/{quoted(calendar_id)}/events/{quoted(event_id)}")
