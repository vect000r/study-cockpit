from pathlib import Path

import pytest
from docling_core.transforms.chunker.hybrid_chunker import HybridChunker
from docling_core.transforms.chunker.tokenizer.base import BaseTokenizer
from docling_core.types.doc import DocItemLabel, DoclingDocument
from hypothesis import given
from hypothesis import strategies as st

from cockpit.config.store import Config
from cockpit.index.chunker import (
    SEPARATOR,
    TOP_LEVEL_DEPTH,
    heading_of,
    hybrid_chunks,
    make_hybrid_chunker,
    pack_blocks,
)
from cockpit.index.models import Chunk
from cockpit.ingest.models import RawBlock
from cockpit.ingest.provenance import assemble
from cockpit.ingest.worker import DEFAULT_CONVERTER, run_in_child
from cockpit.settings import Settings

FIXTURES = Path(__file__).parent / "fixtures"
PARAGRAPH = st.text(alphabet="abc def.", min_size=1, max_size=60).filter(str.strip)
BLOCK_TEXT = st.one_of(
    PARAGRAPH, PARAGRAPH.map(lambda text: f"# {text.strip()}"), PARAGRAPH.map(lambda t: f"### {t}")
)


class WordTokenizer(BaseTokenizer):
    max_tokens: int = 12

    def count_tokens(self, text: str) -> int:
        return len(text.split())

    def get_max_tokens(self) -> int:
        return self.max_tokens

    def get_tokenizer(self):
        return None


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


def test_hybrid_chunks_map_to_blocks_and_contextualize():
    document = DoclingDocument(name="t")
    heading = document.add_heading("Thermodynamics", level=1)
    refs = []
    for sentence in ("one two three four five six", "seven eight nine ten eleven twelve"):
        item = document.add_text(label=DocItemLabel.TEXT, text=sentence, parent=heading)
        refs.append((sentence, item.self_ref))
    raw = [RawBlock(text="# Thermodynamics", kind="title", self_ref=heading.self_ref)]
    raw += [RawBlock(text=text, kind="text", page=1, self_ref=ref) for text, ref in refs]
    body, blocks = assemble(raw)
    chunker = HybridChunker(tokenizer=WordTokenizer(max_tokens=8))
    chunks = hybrid_chunks("d", "c", body, blocks, document.model_dump_json(), chunker)
    assert [chunk.text for chunk in chunks] == [text for text, _ in refs]
    for chunk in chunks:
        assert chunk.text == rebuild(chunk, body)
        assert chunk.spans[0].page == 1
        assert chunk.heading_path == ["Thermodynamics"]
        assert chunk.embed_text.startswith("Thermodynamics\n")


@pytest.mark.docling
def test_hybrid_chunker_on_a_real_pdf(tmp_path):
    settings = Settings(data_dir=tmp_path)
    raw = run_in_child(DEFAULT_CONVERTER, settings, FIXTURES / "two_pages.pdf", False, 600)
    body, blocks = assemble(raw.blocks)
    chunker = make_hybrid_chunker(Config().embedding_model, 512, tmp_path / "models")
    chunks = hybrid_chunks("d", "c", body, blocks, raw.docling_json, chunker)
    assert chunks
    for chunk in chunks:
        assert chunk.text == rebuild(chunk, body)
        assert any(span.page for span in chunk.spans)
    assert any("Thermodynamics" in chunk.embed_text for chunk in chunks)
