from cockpit.index.models import Chunk, Span

FIRST = "Heat flows from hot bodies to cold ones, never the "
SECOND = "other way around in an isolated system."


def make_chunk(chunk_id: str = "c1") -> Chunk:
    text = FIRST.rstrip() + "\n\n" + SECOND
    return Chunk(
        chunk_id=chunk_id,
        doc_id="d",
        course="Physics",
        text=text,
        embed_text=text,
        heading_path=[],
        spans=[
            Span(md_start=0, md_end=len(FIRST.rstrip()), page=3, bboxes=[[1.0, 2.0, 3.0, 4.0]]),
            Span(md_start=50, md_end=50 + len(SECOND), page=4, bboxes=[[5.0, 6.0, 7.0, 8.0]]),
        ],
    )
