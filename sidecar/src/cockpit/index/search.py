from lancedb.rerankers import RRFReranker
from pydantic import BaseModel

from cockpit.index.embedder import Embedder
from cockpit.index.schema import quote
from cockpit.index.store import IndexStore

DEFAULT_K = 8


class Hit(BaseModel):
    chunk_id: str
    title: str
    course: str
    heading_path: list[str]
    text: str
    first_page: int | None
    score: float


def scope_filter(scope: list[str], known: set[str]) -> str:
    unknown = [course for course in scope if course not in known]
    if unknown:
        raise ValueError("Unknown course in scope")
    return f"course IN ({', '.join(quote(course) for course in scope)})"


def search(
    store: IndexStore,
    embedder: Embedder,
    query: str,
    scope: list[str] | None,
    known_courses: set[str],
    k: int = DEFAULT_K,
) -> list[Hit]:
    condition = scope_filter(scope, known_courses) if scope is not None else None
    chunks = store.table("chunks")
    if scope == [] or chunks is None or not chunks.count_rows():
        return []
    request = chunks.search(query_type="hybrid").vector(embedder.embed_query(query)).text(query)
    if condition:
        request = request.where(condition, prefilter=True)
    rows = request.rerank(RRFReranker()).limit(k).to_list()
    if not rows:
        return []
    titles = {row["doc_id"]: row["title"] for row in store.table("documents").search().to_list()}
    return [
        Hit(
            chunk_id=row["chunk_id"],
            title=titles.get(row["doc_id"], ""),
            course=row["course"],
            heading_path=list(row["heading_path"]),
            text=row["text"],
            first_page=row["first_page"],
            score=float(row["_relevance_score"]),
        )
        for row in rows
    ]
