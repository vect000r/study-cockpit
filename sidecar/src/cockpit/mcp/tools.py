from collections.abc import Callable
from typing import Any

from cockpit.citations.models import Marker, Reason
from cockpit.citations.verifier import check_marker
from cockpit.index.embedder import Embedder
from cockpit.index.models import Chunk
from cockpit.index.schema import quote
from cockpit.index.search import search
from cockpit.index.store import IndexStore

MAX_K = 20
MAX_QUERY_CHARS = 500
MAX_CONTEXT = 2
PASSAGE_COLUMNS = ["chunk_id", "doc_id", "course", "ord", "text", "heading_path", "first_page"]
VERIFY_REASONS = {
    Reason.too_short: "quote_too_short",
    Reason.not_found: "quote_not_in_chunk",
}


class ToolFailure(Exception):
    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


class CockpitTools:
    def __init__(
        self,
        store: IndexStore,
        embedder_factory: Callable[[], Embedder],
        known_courses: Callable[[], set[str]],
        default_scope: list[str] | None = None,
    ) -> None:
        self.store = store
        self.embedder_factory = embedder_factory
        self.known_courses = known_courses
        self.default_scope = default_scope
        self.embedder: Embedder | None = None

    def embedder_instance(self) -> Embedder:
        if self.embedder is None:
            self.embedder = self.embedder_factory()
        return self.embedder

    def allowed_courses(self) -> set[str]:
        known = self.known_courses()
        return known if self.default_scope is None else known & set(self.default_scope)

    def effective_scope(self, requested: list[str] | None) -> list[str]:
        allowed = self.allowed_courses()
        if requested is None:
            return sorted(allowed)
        if not set(requested) <= allowed:
            raise ToolFailure("bad_scope")
        return list(dict.fromkeys(requested))

    def list_scopes(self) -> list[dict[str, Any]]:
        documents = self.store.table("documents")
        counts: dict[str, int] = {}
        if documents is not None:
            for row in documents.search().select(["course"]).to_list():
                counts[row["course"]] = counts.get(row["course"], 0) + 1
        return [
            {"course": course, "documents": counts.get(course, 0)}
            for course in sorted(self.allowed_courses())
        ]

    def search(
        self, query: str, scope: list[str] | None = None, k: int = 8
    ) -> list[dict[str, Any]]:
        text = query.strip()[:MAX_QUERY_CHARS]
        if not text:
            raise ToolFailure("empty_query")
        chosen = self.effective_scope(scope)
        hits = search(
            self.store,
            self.embedder_instance(),
            text,
            chosen,
            self.known_courses(),
            max(1, min(k, MAX_K)),
        )
        return [
            {
                "chunk_id": hit.chunk_id,
                "title": hit.title,
                "course": hit.course,
                "page": hit.first_page,
                "heading_path": hit.heading_path,
                "text": hit.text,
            }
            for hit in hits
        ]

    def chunk_rows(self, condition: str) -> list[dict[str, Any]]:
        chunks = self.store.table("chunks")
        if chunks is None:
            return []
        return chunks.search().where(condition).select(PASSAGE_COLUMNS).limit(100).to_list()

    def find_chunk(self, chunk_id: str) -> dict[str, Any]:
        rows = self.chunk_rows(f"chunk_id = {quote(chunk_id)}")
        if not rows or rows[0]["course"] not in self.allowed_courses():
            raise ToolFailure("not_found")
        return rows[0]

    def title_of(self, doc_id: str) -> str:
        rows = self.store.table("documents").search().where(f"doc_id = {quote(doc_id)}").to_list()
        return rows[0]["title"] if rows else ""

    def passage(self, row: dict[str, Any]) -> dict[str, Any]:
        return {
            "chunk_id": row["chunk_id"],
            "title": self.title_of(row["doc_id"]),
            "course": row["course"],
            "page": row["first_page"],
            "heading_path": list(row["heading_path"]),
            "text": row["text"],
        }

    def get_passage(self, chunk_id: str, context: int = 0) -> dict[str, Any]:
        row = self.find_chunk(chunk_id)
        reach = max(0, min(context, MAX_CONTEXT))
        low, high = row["ord"] - reach, row["ord"] + reach
        siblings = self.chunk_rows(
            f"doc_id = {quote(row['doc_id'])} AND ord >= {low} AND ord <= {high}"
            f" AND ord != {row['ord']}"
        )
        siblings.sort(key=lambda sibling: sibling["ord"])
        result = self.passage(row)
        result["neighbours"] = [
            {"chunk_id": sibling["chunk_id"], "text": sibling["text"]} for sibling in siblings
        ]
        return result

    def verify_quote(self, chunk_id: str, quote_text: str) -> dict[str, Any]:
        row = self.find_chunk(chunk_id)
        if not quote_text.strip():
            return {"ok": False, "reason": "empty_quote"}
        chunk = Chunk(
            chunk_id=row["chunk_id"],
            doc_id=row["doc_id"],
            course=row["course"],
            text=row["text"],
            embed_text="",
            heading_path=[],
            spans=[],
        )
        check = check_marker(Marker(chunk_id=chunk_id, quote=quote_text), {chunk_id: chunk})
        if check.ok:
            return {"ok": True, "reason": "exact_match"}
        return {"ok": False, "reason": VERIFY_REASONS[check.reason]}
