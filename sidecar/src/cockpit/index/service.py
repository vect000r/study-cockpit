import threading
from collections.abc import Callable
from pathlib import Path

from pydantic import BaseModel

from cockpit.config.store import Config
from cockpit.index.embedder import Embedder
from cockpit.index.indexer import Indexer
from cockpit.index.notes import note_items
from cockpit.index.schema import Meta
from cockpit.index.sources import source_item, source_items
from cockpit.index.store import IndexStore, index_dir
from cockpit.ingest.models import IngestResult
from cockpit.settings import Settings


class IndexStatus(BaseModel):
    state: str
    model: str
    dim: int
    documents: int
    chunks: int
    stale: bool
    done: int
    total: int


class IndexService:
    def __init__(
        self,
        settings: Settings,
        load_config: Callable[[], Config],
        embedder_factory: Callable[[str], Embedder],
        chunker_factory: Callable[[str], object] | None = None,
    ) -> None:
        self.settings = settings
        self.load_config = load_config
        self.embedder_factory = embedder_factory
        self.chunker_factory = chunker_factory
        self.lock = threading.RLock()
        self.write_lock = threading.Lock()
        self.opened: tuple[tuple[Path, str], IndexStore, Embedder, object] | None = None
        self.state = "idle"
        self.done = 0
        self.total = 0

    def vault(self) -> tuple[Path, Config]:
        config = self.load_config()
        vault = config.vault_path or self.settings.vault_path
        if vault is None:
            raise LookupError("Vault is not configured")
        return vault, config

    def open(self) -> tuple[IndexStore, Embedder, object]:
        vault, config = self.vault()
        key = (vault, config.embedding_model)
        with self.lock:
            if self.opened is None or self.opened[0] != key:
                embedder = self.embedder_factory(config.embedding_model)
                meta = Meta(model=config.embedding_model, dim=embedder.dim)
                store = IndexStore(index_dir(self.settings.data_dir, vault), meta)
                chunker = (
                    self.chunker_factory(config.embedding_model) if self.chunker_factory else None
                )
                self.opened = (key, store, embedder, chunker)
            return self.opened[1:]

    def on_ingest_done(self, result: IngestResult) -> None:
        vault, _ = self.vault()
        store, embedder, chunker = self.open()
        item = source_item(vault, result.course, result.markdown_path, self.settings, chunker)
        if item is not None:
            with self.write_lock:
                Indexer(store, embedder).index_document(*item)

    def rebuild(self) -> bool:
        vault, config = self.vault()
        store, embedder, chunker = self.open()
        with self.lock:
            if self.state == "running":
                return False
            self.state, self.done, self.total = "running", 0, 0

        def progress(done: int, total: int) -> None:
            self.done, self.total = done, total

        def run() -> None:
            try:
                items = source_items(vault, config.courses_dir, self.settings, chunker)
                items += note_items(vault, config.courses_dir, self.settings)
                self.total = len(items)
                with self.write_lock:
                    Indexer(store, embedder).reindex_all(items, progress)
            finally:
                self.state = "idle"

        threading.Thread(target=run, daemon=True).start()
        return True

    def status(self) -> IndexStatus:
        store, _, _ = self.open()
        documents, chunks = store.table("documents"), store.table("chunks")
        return IndexStatus(
            state=self.state,
            model=store.meta.model,
            dim=store.meta.dim,
            documents=documents.count_rows(),
            chunks=chunks.count_rows(),
            stale=store.stale,
            done=self.done,
            total=self.total,
        )
