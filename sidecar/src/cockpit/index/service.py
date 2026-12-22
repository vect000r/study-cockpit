import logging
import threading
from collections.abc import Callable
from pathlib import Path

from pydantic import BaseModel

from cockpit.config.store import Config
from cockpit.index.embedder import Embedder
from cockpit.index.indexer import Indexer
from cockpit.index.notes import is_note_path, note_doc_id, note_item, note_items
from cockpit.index.schema import NOTE, Meta, quote
from cockpit.index.sources import source_item, source_items
from cockpit.index.store import IndexStore, index_dir
from cockpit.index.watcher import VaultWatcher
from cockpit.ingest.models import IngestResult
from cockpit.settings import Settings

log = logging.getLogger(__name__)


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
        self.watcher: VaultWatcher | None = None
        self.watch_requested = False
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

    def release_embedder(self) -> None:
        opened = self.opened
        release = getattr(opened[2], "release", None) if opened else None
        if release is not None:
            release()

    def on_ingest_done(self, result: IngestResult) -> None:
        vault, _ = self.vault()
        store, embedder, chunker = self.open()
        item = source_item(vault, result.course, result.markdown_path, self.settings, chunker)
        if item is not None:
            with self.write_lock:
                Indexer(store, embedder).index_document(*item)

    def sync_notes(self) -> None:
        vault, config = self.vault()
        store, embedder, _ = self.open()
        items = note_items(vault, config.courses_dir, self.settings)
        kept = {record.doc_id for record, _ in items}
        with self.write_lock:
            indexer = Indexer(store, embedder)
            for item in items:
                indexer.index_document(*item, refresh=False)
            stale = store.table("documents").search().where(f"kind = {quote(NOTE)}").to_list()
            for row in stale:
                if row["doc_id"] not in kept:
                    indexer.remove_document(row["doc_id"], refresh=False)
            store.refresh_fts()

    def sync_paths(self, paths: set[Path]) -> None:
        vault, config = self.vault()
        store, embedder, _ = self.open()
        with self.write_lock:
            indexer = Indexer(store, embedder)
            for path in sorted(paths):
                if not is_note_path(path, vault, config.courses_dir):
                    continue
                item = note_item(vault, config.courses_dir, path, self.settings)
                if item is not None:
                    indexer.index_document(*item, refresh=False)
                elif not path.exists():
                    relative = path.relative_to(vault).as_posix()
                    indexer.remove_document(note_doc_id(relative), refresh=False)
            store.refresh_fts()

    def start_watching(self) -> bool:
        self.watch_requested = True
        return self.refresh_watching()

    def refresh_watching(self) -> bool:
        if not self.watch_requested:
            return False
        with self.lock:
            try:
                vault, _ = self.vault()
            except LookupError:
                self.drop_watcher()
                return False
            if not vault.is_dir():
                log.warning("vault folder %s is missing; not watching notes", vault)
                self.drop_watcher()
                return False
            if self.watcher is not None and self.watcher.vault == vault:
                return True
            self.drop_watcher()
            self.watcher = VaultWatcher(vault, self.sync_paths, self.settings.watch_debounce)
            self.watcher.start()
        threading.Thread(target=self.sync_notes, daemon=True).start()
        return True

    def drop_watcher(self) -> None:
        if self.watcher is not None:
            self.watcher.stop()
            self.watcher = None

    def stop_watching(self) -> None:
        self.watch_requested = False
        with self.lock:
            self.drop_watcher()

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
        if self.opened is None:
            _, config = self.vault()
            return IndexStatus(
                state="loading",
                model=config.embedding_model,
                dim=0,
                documents=0,
                chunks=0,
                stale=False,
                done=0,
                total=0,
            )
        store, _, _ = self.open()
        documents, chunks = store.table("documents"), store.table("chunks")
        return IndexStatus(
            state=self.state,
            model=store.meta.model,
            dim=store.meta.dim,
            documents=documents.count_rows() if documents is not None else 0,
            chunks=chunks.count_rows() if chunks is not None else 0,
            stale=store.stale,
            done=self.done,
            total=self.total,
        )
