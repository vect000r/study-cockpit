import json
from pathlib import Path

from cockpit.ingest.models import Block, RawBlock

BLOCK_SEPARATOR = "\n\n"
HEADER_END = "\n---\n\n"


def assemble(raw_blocks: list[RawBlock]) -> tuple[str, list[Block]]:
    parts: list[str] = []
    blocks: list[Block] = []
    cursor = 0
    for raw in raw_blocks:
        text = raw.text.strip("\n")
        if not text.strip():
            continue
        if parts:
            cursor += len(BLOCK_SEPARATOR)
        blocks.append(
            Block(
                block_id=f"b{len(blocks) + 1:04d}",
                page=raw.page,
                bboxes=raw.bboxes if raw.page is not None else [],
                md_start=cursor,
                md_end=cursor + len(text),
                kind=raw.kind,
                self_ref=raw.self_ref,
            )
        )
        parts.append(text)
        cursor += len(text)
    return BLOCK_SEPARATOR.join(parts) + "\n", blocks


def body_of(markdown: str) -> str:
    return markdown[markdown.index(HEADER_END, 3) + len(HEADER_END) :]


def write_provenance(path: Path, blocks: list[Block]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = json.dumps([block.model_dump() for block in blocks], indent=2, ensure_ascii=False)
    with path.open("w", encoding="utf-8", newline="\n") as stream:
        stream.write(payload)


def read_provenance(path: Path) -> list[Block]:
    with path.open(encoding="utf-8", newline="") as stream:
        return [Block.model_validate(item) for item in json.load(stream)]
