import json
from collections.abc import Callable
from datetime import UTC, datetime

from pydantic import BaseModel

from cockpit.index.embedder import Embedder
from cockpit.index.models import Chunk
from cockpit.index.schema import quote
from cockpit.index.store import IndexStore

Progress = Callable[[int, int], None]
ChunkMaker = Callable[[], list[Chunk]]


class DocumentRecord(BaseModel):
    doc_id: str
    course: str
    path: str
    kind: str
    sha256: str
    title: str


class Indexer:
    def __init__(self, store: IndexStore, embedder: Embedder) -> None:
        self.store = store
        self.embedder = embedder

    def indexed_sha(self, doc_id: str) -> str | None:
        rows = (
            self.store.table("documents")
            .search()
            .where(f"doc_id = {quote(doc_id)}")
            .limit(1)
            .to_list()
        )
        return rows[0]["sha256"] if rows else None

    def remove_document(self, doc_id: str, refresh: bool = True) -> None:
        condition = f"doc_id = {quote(doc_id)}"
        self.store.table("documents").delete(condition)
        self.store.table("chunks").delete(condition)
        if refresh:
            self.store.refresh_fts()

    def index_document(
        self, record: DocumentRecord, make_chunks: ChunkMaker, refresh: bool = True
    ) -> bool:
        if self.indexed_sha(record.doc_id) == record.sha256:
            return False
        self.remove_document(record.doc_id, refresh=False)
        chunks = make_chunks()
        vectors = self.embedder.embed_documents([chunk.embed_text for chunk in chunks])
        rows = [
            {
                "chunk_id": chunk.chunk_id,
                "doc_id": chunk.doc_id,
                "course": chunk.course,
                "ord": ordinal,
                "text": chunk.text,
                "embed_text": chunk.embed_text,
                "heading_path": chunk.heading_path,
                "spans_json": json.dumps([span.model_dump() for span in chunk.spans]),
                "first_page": next((s.page for s in chunk.spans if s.page is not None), None),
                "vector": vector,
            }
            for ordinal, (chunk, vector) in enumerate(zip(chunks, vectors, strict=True))
        ]
        when = datetime.now(UTC).isoformat(timespec="seconds")
        self.store.table("documents").add([{**record.model_dump(), "indexed_at": when}])
        if rows:
            self.store.table("chunks").add(rows)
        if refresh:
            self.store.refresh_fts()
        return True

    def reindex_all(
        self, items: list[tuple[DocumentRecord, ChunkMaker]], progress: Progress | None = None
    ) -> None:
        self.store.reset()
        for done, (record, make_chunks) in enumerate(items, start=1):
            self.index_document(record, make_chunks, refresh=False)
            if progress:
                progress(done, len(items))
        self.store.refresh_fts()
        self.store.stale = False
