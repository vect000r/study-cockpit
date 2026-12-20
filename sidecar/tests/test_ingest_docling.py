from pathlib import Path

import pytest

from cockpit.ingest.models import RawDocument
from cockpit.ingest.provenance import assemble
from cockpit.ingest.worker import DEFAULT_CONVERTER, run_in_child
from cockpit.settings import Settings

pytestmark = pytest.mark.docling

FIXTURES = Path(__file__).parent / "fixtures"
PAGE_WIDTH = 595.3
PAGE_HEIGHT = 841.9


@pytest.fixture
def settings(tmp_path: Path) -> Settings:
    return Settings(data_dir=tmp_path / "data")


def parse(path: Path, settings: Settings) -> RawDocument:
    return run_in_child(DEFAULT_CONVERTER, settings, path, False, 600)


def test_pdf_blocks_have_pages_boxes_and_exact_spans(settings):
    raw = parse(FIXTURES / "two_pages.pdf", settings)
    body, blocks = assemble(raw.blocks)
    assert raw.pages == 2
    assert raw.parser.startswith("docling ")
    assert {block.page for block in blocks} == {1, 2}
    for block in blocks:
        assert body[block.md_start : block.md_end].strip()
        assert block.self_ref.startswith("#/")
        for x0, y0, x1, y1 in block.bboxes:
            assert 0 <= x0 < x1 <= PAGE_WIDTH and 0 <= y0 < y1 <= PAGE_HEIGHT
    assert "Thermodynamics" in body[blocks[0].md_start : blocks[0].md_end]
    assert blocks[0].bboxes[0][1] < PAGE_HEIGHT / 4
    assert '"texts"' in raw.docling_json


def test_docx_has_no_page_geometry(settings):
    raw = parse(FIXTURES / "notes.docx", settings)
    body, blocks = assemble(raw.blocks)
    assert raw.pages is None
    assert all(block.page is None and block.bboxes == [] for block in blocks)
    assert "Course Notes" in body
