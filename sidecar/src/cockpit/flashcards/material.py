import json
import re
from collections.abc import Iterable
from pathlib import Path

from cockpit.flashcards.generate import (
    Generated,
    GenerateRequest,
    GenerationError,
    draft_cards,
    verify,
)
from cockpit.index.models import Chunk, Span
from cockpit.index.schema import quote
from cockpit.index.store import IndexStore
from cockpit.llm.backend import ChatBackend
from cockpit.llm.prompts import card_prompt

MAX_MATERIAL_CHARS = 60000
UNSAFE_TITLE = re.compile(r"[|\[\]]")
TURN_START = "**Question**"


class ChunkSource:
    def __init__(self, store: IndexStore) -> None:
        self.store = store

    def rows(self, condition: str) -> list[dict]:
        table = self.store.table("chunks")
        if table is None:
            return []
        return table.search().where(condition).limit(1000).to_list()

    def chunk(self, row: dict) -> Chunk:
        return Chunk(
            chunk_id=row["chunk_id"],
            doc_id=row["doc_id"],
            course=row["course"],
            text=row["text"],
            embed_text="",
            heading_path=list(row["heading_path"]),
            spans=[Span.model_validate(span) for span in json.loads(row["spans_json"])],
        )

    def by_ids(self, ids: Iterable[str]) -> dict[str, Chunk]:
        wanted = list(dict.fromkeys(ids))
        if not wanted:
            return {}
        condition = "chunk_id IN (" + ", ".join(quote(item) for item in wanted) + ")"
        return {row["chunk_id"]: self.chunk(row) for row in self.rows(condition)}

    def of_document(self, doc_id: str, pages: list[int] | None) -> list[Chunk]:
        chunks = [self.chunk(row) for row in self.rows(f"doc_id = {quote(doc_id)}")]
        chunks.sort(key=lambda chunk: chunk.chunk_id)
        if pages is None:
            return chunks
        wanted = set(pages)
        return [c for c in chunks if wanted & {s.page for s in c.spans if s.page is not None}]

    def document(self, doc_id: str) -> tuple[str, str]:
        table = self.store.table("documents")
        rows = table.search().where(f"doc_id = {quote(doc_id)}").limit(1).to_list() if table else []
        if not rows:
            return "", ""
        return Path(rows[0]["path"]).stem, UNSAFE_TITLE.sub(" ", rows[0]["title"]).strip()


def render_material(chunks: list[Chunk]) -> str:
    parts = [f"[chunk_id: {chunk.chunk_id}]\n{chunk.text}" for chunk in chunks]
    return "\n\n".join(parts)[:MAX_MATERIAL_CHARS]


def turn_text(transcript: str, turn: int) -> str | None:
    blocks = transcript.split(TURN_START)[1:]
    if turn > len(blocks):
        return None
    return TURN_START + blocks[turn - 1]


def gather(
    source: ChunkSource, request: GenerateRequest, transcript: str | None
) -> tuple[str, bool]:
    origin = request.origin
    if origin.chunk_ids:
        chunks = list(source.by_ids(origin.chunk_ids).values())
    elif origin.doc_id:
        chunks = source.of_document(origin.doc_id, origin.pages)
    elif transcript is not None and origin.turn is not None:
        text = turn_text(transcript, origin.turn)
        if text is None:
            raise GenerationError("no_material")
        return text[:MAX_MATERIAL_CHARS], True
    else:
        raise GenerationError("no_material")
    chunks = [chunk for chunk in chunks if chunk.course == request.course]
    if not chunks:
        raise GenerationError("no_material")
    return render_material(chunks), False


async def generate(
    backend: ChatBackend,
    request: GenerateRequest,
    material: str,
    search_tools: bool,
    source: ChunkSource,
    known_fronts: set[str],
) -> Generated:
    prompt = card_prompt(request.style, request.count, material, search_tools)
    drafts = (await draft_cards(backend, prompt, request.course))[: request.count]
    chunks = source.by_ids(draft.chunk_id for draft in drafts)
    documents = {doc: source.document(doc) for doc in {chunk.doc_id for chunk in chunks.values()}}
    return verify(drafts, chunks, request.course, documents, known_fronts)
