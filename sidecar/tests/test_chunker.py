from pathlib import Path

from hypothesis import given
from hypothesis import strategies as st

from cockpit.index.chunker import (
    SEPARATOR,
    TOP_LEVEL_DEPTH,
    heading_of,
    pack_blocks,
)
from cockpit.index.models import Chunk
from cockpit.ingest.models import RawBlock
from cockpit.ingest.provenance import assemble

FIXTURES = Path(__file__).parent / "fixtures"
PARAGRAPH = st.text(alphabet="abc def.", min_size=1, max_size=60).filter(str.strip)
BLOCK_TEXT = st.one_of(
    PARAGRAPH, PARAGRAPH.map(lambda text: f"# {text.strip()}"), PARAGRAPH.map(lambda t: f"### {t}")
)


def rebuild(chunk: Chunk, body: str) -> str:
    return SEPARATOR.join(body[span.md_start : span.md_end] for span in chunk.spans)


@given(
    st.lists(BLOCK_TEXT, min_size=1, max_size=12),
    st.integers(40, 200),
    st.integers(0, 2),
)
def test_packer_keeps_invariant_and_bounds(texts, target, overlap):
    body, blocks = assemble([RawBlock(text=text, kind="text") for text in texts])
    chunks = pack_blocks("d", "c", body, blocks, target, overlap)
    longest = max(block.md_end - block.md_start for block in blocks)
    covered = set()
    for chunk in chunks:
        assert chunk.text == rebuild(chunk, body)
        assert len(chunk.text) <= max(target, longest)
        covered |= {span.md_start for span in chunk.spans}
        for span in chunk.spans[1:]:
            found = heading_of(body[span.md_start : span.md_end])
            assert found is None or found[0] > TOP_LEVEL_DEPTH
    assert covered == {block.md_start for block in blocks}
    assert [chunk.chunk_id for chunk in chunks] == [f"d:{n}" for n in range(len(chunks))]


def test_packer_splits_at_headings_and_tracks_provenance():
    raw = [
        RawBlock(text="# Entropia", kind="title", page=1, bboxes=[[1, 2, 3, 4]]),
        RawBlock(text="## Pierwsza zasada", kind="section_header", page=1),
        RawBlock(text="Energia jest zachowana.", kind="text", page=1, bboxes=[[5, 6, 7, 8]]),
        RawBlock(text="## Druga zasada", kind="section_header", page=2),
        RawBlock(text="Entropia rośnie.", kind="text", page=2),
    ]
    body, blocks = assemble(raw)
    chunks = pack_blocks("d", "c", body, blocks, 1000, 0)
    assert [chunk.heading_path for chunk in chunks] == [
        ["Entropia"],
        ["Entropia", "Pierwsza zasada"],
        ["Entropia", "Druga zasada"],
    ]
    assert chunks[1].spans[-1].page == 1 and chunks[1].spans[-1].bboxes == [[5, 6, 7, 8]]
    assert chunks[2].spans[0].page == 2
    assert chunks[1].embed_text.startswith("Entropia\nPierwsza zasada\n")
