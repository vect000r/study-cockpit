from cockpit.ingest.models import RawBlock
from cockpit.ingest.provenance import (
    HEADER_END,
    assemble,
    body_of,
    read_provenance,
    write_provenance,
)


def raw(text: str, page: int | None = 1) -> RawBlock:
    return RawBlock(text=text, kind="text", page=page, bboxes=[[1.0, 2.0, 3.0, 4.0]])


def test_spans_slice_to_block_text():
    texts = ["# Tytuł", "Zażółć gęślą jaźń.", "- punkt", "Ostatni akapit"]
    body, blocks = assemble([raw(text) for text in texts])
    assert [body[block.md_start : block.md_end] for block in blocks] == texts
    assert body.endswith("\n")


def test_empty_blocks_are_skipped_and_ids_are_sequential():
    body, blocks = assemble([raw("a"), raw("   "), raw(""), raw("b")])
    assert [block.block_id for block in blocks] == ["b0001", "b0002"]
    assert body == "a\n\nb\n"


def test_non_pdf_blocks_have_no_page_geometry():
    _, blocks = assemble([raw("text", page=None)])
    assert blocks[0].page is None
    assert blocks[0].bboxes == []


def test_body_of_returns_text_after_front_matter():
    markdown = f"---\ndoc_id: x\n---\n\n---\nbody{HEADER_END[:0]}"
    assert body_of("---\ndoc_id: x" + HEADER_END + "first\n") == "first\n"
    assert body_of(markdown).startswith("---\nbody")


def test_provenance_round_trip(tmp_path):
    _, blocks = assemble([raw("one"), raw("two", page=2)])
    path = tmp_path / "nested" / "doc.json"
    write_provenance(path, blocks)
    assert read_provenance(path) == blocks
