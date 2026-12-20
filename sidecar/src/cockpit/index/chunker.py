import re
from pathlib import Path

from cockpit.index.models import Chunk, Span
from cockpit.ingest.models import Block

SEPARATOR = "\n\n"
HEADING = re.compile(r"(#{1,6}) +(.+)")
TOP_LEVEL_DEPTH = 2


def slice_of(body: str, block: Block) -> str:
    return body[block.md_start : block.md_end]


def heading_of(text: str) -> tuple[int, str] | None:
    found = HEADING.match(text)
    return (len(found.group(1)), found.group(2).strip()) if found else None


def heading_paths(body: str, blocks: list[Block]) -> list[list[str]]:
    path: list[str] = []
    paths = []
    for block in blocks:
        found = heading_of(slice_of(body, block))
        if found:
            path = [*path[: found[0] - 1], found[1]]
        paths.append(path)
    return paths


def build_chunk(
    doc_id: str,
    course: str,
    body: str,
    blocks: list[Block],
    indexes: list[int],
    heading_path: list[str],
    embed_text: str | None = None,
) -> Chunk:
    text = SEPARATOR.join(slice_of(body, blocks[index]) for index in indexes)
    spans = [
        Span(
            md_start=blocks[index].md_start,
            md_end=blocks[index].md_end,
            page=blocks[index].page,
            bboxes=blocks[index].bboxes,
        )
        for index in indexes
    ]
    return Chunk(
        chunk_id="",
        doc_id=doc_id,
        course=course,
        text=text,
        embed_text=embed_text or "\n".join([*heading_path, text]),
        heading_path=heading_path,
        spans=spans,
    )


def number(doc_id: str, chunks: list[Chunk]) -> list[Chunk]:
    return [
        chunk.model_copy(update={"chunk_id": f"{doc_id}:{ordinal}"})
        for ordinal, chunk in enumerate(chunks)
    ]


def width(sizes: list[int], indexes: list[int]) -> int:
    return sum(sizes[index] for index in indexes) + len(SEPARATOR) * max(len(indexes) - 1, 0)


def pack_blocks(
    doc_id: str, course: str, body: str, blocks: list[Block], target: int, overlap: int
) -> list[Chunk]:
    paths = heading_paths(body, blocks)
    sizes = [block.md_end - block.md_start for block in blocks]
    groups: list[list[int]] = []
    current: list[int] = []
    for index, block in enumerate(blocks):
        found = heading_of(slice_of(body, block))
        top = found is not None and found[0] <= TOP_LEVEL_DEPTH
        if current and (top or width(sizes, [*current, index]) > target):
            groups.append(current)
            current = [] if top or not overlap else current[-overlap:]
            while current and width(sizes, [*current, index]) > target:
                current = current[1:]
        current.append(index)
    if current:
        groups.append(current)
    chunks = [build_chunk(doc_id, course, body, blocks, group, paths[group[0]]) for group in groups]
    return number(doc_id, chunks)


def make_hybrid_chunker(model_id: str, max_tokens: int, cache_dir: Path):
    from docling.chunking import HybridChunker
    from docling_core.transforms.chunker.tokenizer.huggingface import HuggingFaceTokenizer
    from transformers import AutoTokenizer

    tokenizer = AutoTokenizer.from_pretrained(model_id, cache_dir=str(cache_dir))
    return HybridChunker(tokenizer=HuggingFaceTokenizer(tokenizer=tokenizer, max_tokens=max_tokens))


def hybrid_chunks(
    doc_id: str, course: str, body: str, blocks: list[Block], docling_json: str, chunker
) -> list[Chunk]:
    from docling_core.types.doc import DoclingDocument

    document = DoclingDocument.model_validate_json(docling_json)
    by_ref = {block.self_ref: index for index, block in enumerate(blocks) if block.self_ref}
    chunks = []
    for raw in chunker.chunk(document):
        indexes = sorted(
            {by_ref[item.self_ref] for item in raw.meta.doc_items if item.self_ref in by_ref}
        )
        if indexes:
            headings = list(raw.meta.headings or [])
            chunks.append(
                build_chunk(
                    doc_id, course, body, blocks, indexes, headings, chunker.contextualize(raw)
                )
            )
    return number(doc_id, chunks)
