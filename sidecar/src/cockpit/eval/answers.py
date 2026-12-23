import shutil
from collections.abc import Callable
from pathlib import Path

from pydantic import BaseModel

from cockpit.chat.models import ChatRequest
from cockpit.chat.service import ChatService
from cockpit.chat.state import ChatStore
from cockpit.citations.models import AnswerResult
from cockpit.citations.normalise import normalise
from cockpit.config.store import Config
from cockpit.eval.models import GoldenItem
from cockpit.index.embedder import Embedder
from cockpit.index.indexer import Indexer
from cockpit.index.search import Hit, search
from cockpit.index.service import IndexService
from cockpit.index.sources import source_items
from cockpit.llm.backend import ChatBackend
from cockpit.settings import Settings
from cockpit.vault.courses import list_courses

BackendMaker = Callable[[GoldenItem, "EvalSession"], ChatBackend]
EVAL_MODEL = "eval"


class ItemRun(BaseModel):
    item_id: str
    result: AnswerResult | None = None
    error: str | None = None
    tools: list[str] = []


class EvalSession:
    def __init__(
        self,
        source_vault: Path,
        workdir: Path,
        embedder: Embedder,
        make_backend: BackendMaker,
        settings: Settings | None = None,
    ) -> None:
        self.vault = workdir / "vault"
        shutil.copytree(source_vault, self.vault)
        data_dir = workdir / "data"
        self.settings = settings or Settings(data_dir=data_dir, vault_path=self.vault)
        self.config = Config(vault_path=self.vault, embedding_model=EVAL_MODEL)
        self.embedder = embedder
        self.make_backend = make_backend
        self.current: GoldenItem | None = None
        self.index = IndexService(self.settings, lambda: self.config, lambda _model: embedder)
        self.chat = ChatService(self.index, self.backend, ChatStore(self.settings.data_dir))
        self.build_index()

    def backend(self) -> ChatBackend:
        if self.current is None:
            raise RuntimeError("no item is being evaluated")
        return self.make_backend(self.current, self)

    def build_index(self) -> None:
        store, embedder = self.index.open()
        items = source_items(self.vault, self.config.courses_dir, self.settings)
        Indexer(store, embedder).reindex_all(items)

    def known_courses(self) -> set[str]:
        return {course.name for course in list_courses(self.vault, self.config.courses_dir)}

    def search(self, query: str, scope: list[str] | None) -> list[Hit]:
        store, embedder = self.index.open()
        return search(store, embedder, query, scope, self.known_courses())

    def find_chunks(self, text: str) -> list[str]:
        store, _ = self.index.open()
        table = store.table("chunks")
        needle = normalise(text)[0]
        if table is None or not needle:
            return []
        rows = table.search().select(["chunk_id", "text"]).to_list()
        return [row["chunk_id"] for row in rows if needle in normalise(row["text"])[0]]

    def request_for(self, item: GoldenItem) -> ChatRequest:
        everything = item.scope == "all"
        return ChatRequest(
            course=None if everything else item.scope,
            search_everything=everything,
            message=item.question,
        )

    async def run_item(self, item: GoldenItem) -> ItemRun:
        self.current = item
        run = ItemRun(item_id=item.id)
        turn = self.chat.begin(self.request_for(item))
        async for name, payload in self.chat.stream(turn):
            if name == "progress" and payload.get("kind") == "tool":
                run.tools.append(payload["name"])
            elif name == "answer":
                run.result = AnswerResult.model_validate(payload["result"])
            elif name == "error":
                run.error = payload["code"]
        return run

    async def run_all(self, items: list[GoldenItem], limit: int | None = None) -> list[ItemRun]:
        chosen = items if limit is None else items[: max(0, limit)]
        return [await self.run_item(item) for item in chosen]
