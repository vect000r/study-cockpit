import asyncio
import time
from pathlib import Path

from fastapi.testclient import TestClient

from cockpit.api.app import create_app
from cockpit.llm.backend import ErrorEvent, Final, TextDelta
from cockpit.settings import Settings
from conftest import PORT, TOKEN
from vault_files import make_vault

AUTH = {"Authorization": f"Bearer {TOKEN}"}


class FakeBackend:
    def __init__(self, events: list, gate: asyncio.Event | None = None) -> None:
        self.events = events
        self.gate = gate
        self.calls: list[tuple] = []
        self.cancelled = False
        self.loop: asyncio.AbstractEventLoop | None = None

    async def start(self, prompt, scope, session_id):
        self.calls.append((prompt, scope, session_id))
        self.loop = asyncio.get_running_loop()
        for event in self.events:
            yield event
            if self.gate is not None and isinstance(event, TextDelta):
                await self.gate.wait()
                if self.cancelled:
                    yield ErrorEvent(code="cancelled")
                    return

    def cancel(self) -> None:
        self.cancelled = True
        if self.gate is not None and self.loop is not None:
            self.loop.call_soon_threadsafe(self.gate.set)


def answer_events(text: str, session: str = "s-1") -> list:
    return [TextDelta(text="x"), Final(text=text, session_id=session)]


def indexed_app(tmp_path: Path, backend: FakeBackend):
    vault = make_vault(tmp_path)
    app = create_app(
        TOKEN, PORT, Settings(data_dir=tmp_path / "data"), backend_factory=lambda: backend
    )
    api = TestClient(app, base_url=f"http://127.0.0.1:{PORT}")
    api.put("/config", headers=AUTH, json={"vault_path": str(vault)})
    api.post("/index/rebuild", headers=AUTH)
    for _ in range(100):
        status = api.get("/index/status", headers=AUTH).json()
        if status["state"] == "idle" and status["documents"] == 3:
            break
        time.sleep(0.1)
    hit = api.post("/search", headers=AUTH, json={"query": "kwas solny"}).json()[0]
    return app, api, vault, hit["chunk_id"]


def cited(chunk_id: str) -> str:
    return f'Kwas solny reaguje z zasadą. [[cite:{chunk_id}|"Kwas solny reaguje z zasadą"]]'
