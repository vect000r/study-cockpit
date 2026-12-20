from pathlib import Path

from hypothesis import example, given
from hypothesis import strategies as st

from cockpit.index.notes import is_note_path, note_blocks, note_doc_id, note_item, note_items
from cockpit.settings import Settings

LINES = ["# Title", "## Sub", "text line", "- item", "  continued", "```", "code", "", "1. one"]
FRONT = "---\ntitle: x\n---\n"


@example(lines=["```", "code", ""], front=False)
@given(st.lists(st.sampled_from(LINES), max_size=24), st.booleans())
def test_block_spans_slice_back_to_block_text(lines: list[str], front: bool) -> None:
    text = (FRONT if front else "") + "\n".join(lines)
    blocks = note_blocks(text)
    floor = len(FRONT) if front else 0
    previous = floor
    for block in blocks:
        piece = text[block.md_start : block.md_end]
        assert piece and piece == piece.strip()
        assert block.md_start >= previous
        assert block.page is None
        previous = block.md_end


def test_block_kinds() -> None:
    text = "# Head\n\npara one\nstill\n\n- a\n- b\n\n```py\nx = 1\n\ny = 2\n```\n"
    kinds = [block.kind for block in note_blocks(text)]
    assert kinds == ["heading", "paragraph", "list", "list", "code"]


def test_excluded_folders_are_ignored(tmp_path: Path) -> None:
    vault = tmp_path
    for relative in (
        "Courses/Fizyka/a.md",
        "Courses/Fizyka/deep/b.md",
        "Courses/Fizyka/Sources/_files/c.md",
        "Courses/Fizyka/Chats/d.md",
        "Courses/Fizyka/Flashcards/e.md",
        "Courses/Fizyka/Sources/f.md",
        "Courses/top.md",
        "Other/g.md",
    ):
        (vault / relative).parent.mkdir(parents=True, exist_ok=True)
        (vault / relative).write_text("# T\n\ntext", encoding="utf-8")
    found = {record.path for record, _ in note_items(vault, "Courses", Settings(data_dir=tmp_path))}
    assert found == {
        "Courses/Fizyka/a.md",
        "Courses/Fizyka/deep/b.md",
        "Courses/Fizyka/Sources/f.md",
    }
    assert not is_note_path(vault / "Courses/top.md", vault, "Courses")


def test_note_record_and_chunk_spans(tmp_path: Path) -> None:
    note = tmp_path / "Courses" / "Fizyka" / "n.md"
    note.parent.mkdir(parents=True)
    text = FRONT + "# Ruch\n\nPierwsza zasada dynamiki.\n"
    note.write_bytes(text.encode("utf-8"))
    record, make_chunks = note_item(tmp_path, "Courses", note, Settings(data_dir=tmp_path))
    assert record.doc_id == note_doc_id("Courses/Fizyka/n.md")
    assert record.kind == "note" and record.course == "Fizyka"
    chunk = make_chunks()[0]
    assert chunk.heading_path == ["Ruch"] and chunk.spans[0].page is None
    assert all(text[span.md_start : span.md_end] in chunk.text for span in chunk.spans)
    assert chunk.spans[0].md_start >= len(FRONT)
