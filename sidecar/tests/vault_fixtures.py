from cockpit.index.chunker import pack_blocks
from cockpit.index.indexer import ChunkMaker, DocumentRecord
from cockpit.index.schema import SOURCE
from cockpit.ingest.models import RawBlock
from cockpit.ingest.provenance import assemble

DOCUMENTS = {
    "Fizyka": ("Termodynamika", ["# Energia", "Źródło energii cieplnej to słońce.", "Entropia."]),
    "Chemia": ("Kwasy", ["# Reakcje", "Kwas solny reaguje z zasadą i tworzy sól."]),
    "Biologia": ("Komórka", ["# Organelle", "Mitochondria wytwarzają ATP w komórce."]),
}


def make_item(
    course: str, title: str, texts: list[str], target: int = 1000
) -> tuple[DocumentRecord, ChunkMaker]:
    body, blocks = assemble([RawBlock(text=text, kind="text", page=1) for text in texts])
    doc_id = f"{course}-{title}"
    record = DocumentRecord(
        doc_id=doc_id, course=course, path=f"{title}.md", kind=SOURCE, sha256=doc_id, title=title
    )
    return record, lambda: pack_blocks(doc_id, course, body, blocks, target, 0)


def make_items() -> list[tuple[DocumentRecord, ChunkMaker]]:
    return [make_item(course, title, texts) for course, (title, texts) in DOCUMENTS.items()]
