import io
from pathlib import Path

import pytest

from cockpit.ingest.convert import convert
from cockpit.ingest.fast import FastConverter
from cockpit.ingest.models import IngestError
from cockpit.ingest.provenance import assemble, body_of
from cockpit.settings import Settings
from cockpit.vault.courses import create_course

FIXTURES = Path(__file__).parent / "fixtures"
PAGE_WIDTH = 595.3
PAGE_HEIGHT = 841.9
POLISH_WORDS = ("łódzkich", "ćwiczeniach", "polskich")


@pytest.fixture
def converter(tmp_path: Path) -> FastConverter:
    return FastConverter(Settings(data_dir=tmp_path / "data"))


@pytest.fixture(scope="module")
def scan_png() -> bytes:
    import pypdfium2 as pdfium

    document = pdfium.PdfDocument(str(FIXTURES / "scanned_page.pdf"))
    image = document[0].render(scale=2).to_pil()
    buffer = io.BytesIO()
    image.save(buffer, format="PNG")
    document.close()
    return buffer.getvalue()


def body(raw) -> str:
    text, _ = assemble(raw.blocks)
    return text


def test_pdf_blocks_have_pages_boxes_and_exact_spans(converter):
    raw = converter.convert(FIXTURES / "two_pages.pdf", False)
    text, blocks = assemble(raw.blocks)
    assert raw.pages == 2
    assert raw.parser.startswith("cockpit-fast ")
    assert {block.page for block in blocks} == {1, 2}
    for block in blocks:
        assert text[block.md_start : block.md_end].strip()
        for x0, y0, x1, y1 in block.bboxes:
            assert 0 <= x0 < x1 <= PAGE_WIDTH and 0 <= y0 < y1 <= PAGE_HEIGHT
    assert "Thermodynamics" in text[blocks[0].md_start : blocks[0].md_end]
    assert blocks[0].bboxes[0][1] < PAGE_HEIGHT / 4


def test_scanned_pdf_is_read_with_ocr_even_without_asking(converter):
    text = body(converter.convert(FIXTURES / "scanned_page.pdf", False))
    for word in POLISH_WORDS:
        assert word in text


def test_docx_has_no_page_geometry(converter):
    raw = converter.convert(FIXTURES / "notes.docx", False)
    assert raw.pages is None
    assert all(block.page is None and block.bboxes == [] for block in raw.blocks)
    assert "Course Notes" in body(raw)


def test_images_are_read_with_ocr(converter, scan_png, tmp_path):
    path = tmp_path / "scan.png"
    path.write_bytes(scan_png)
    text = body(converter.convert(path, False))
    for word in POLISH_WORDS:
        assert word in text


def test_slides_made_of_pictures_are_read_with_ocr(converter, scan_png, tmp_path):
    from pptx import Presentation

    deck = Presentation()
    slide = deck.slides.add_slide(deck.slide_layouts[6])
    slide.shapes.add_picture(io.BytesIO(scan_png), 0, 0, width=deck.slide_width)
    texted = deck.slides.add_slide(deck.slide_layouts[1])
    texted.shapes.title.text = "Entropia"
    texted.placeholders[1].text = "Druga zasada termodynamiki"
    path = tmp_path / "deck.pptx"
    deck.save(path)
    raw = converter.convert(path, False)
    text = body(raw)
    for word in POLISH_WORDS:
        assert word in text
    assert "Entropia" in text and "Druga zasada termodynamiki" in text
    assert text.index("łódzkich") < text.index("Entropia")


def test_html_skips_scripts_and_keeps_headings(converter, tmp_path):
    path = tmp_path / "page.html"
    path.write_text(
        "<html><head><script>var hidden = 1;</script></head><body>"
        "<h1>Gramatyka</h1><p>Zdanie złożone.</p><ul><li>punkt</li></ul></body></html>",
        encoding="utf-8",
    )
    text = body(converter.convert(path, False))
    assert "# Gramatyka" in text
    assert "Zdanie złożone." in text
    assert "- punkt" in text
    assert "hidden" not in text


def test_markdown_is_split_into_blocks(converter, tmp_path):
    path = tmp_path / "notes.md"
    path.write_text("# Title\n\nFirst paragraph.\n\nSecond paragraph.\n", encoding="utf-8")
    raw = converter.convert(path, False)
    assert [block.text for block in raw.blocks] == [
        "# Title",
        "First paragraph.",
        "Second paragraph.",
    ]


def test_unknown_type_is_rejected(converter, tmp_path):
    path = tmp_path / "data.xyz"
    path.write_text("x")
    with pytest.raises(IngestError):
        converter.convert(path, False)


def test_convert_writes_vault_files_for_a_real_pdf(tmp_path):
    settings = Settings(data_dir=tmp_path / "data")
    vault = tmp_path / "vault"
    vault.mkdir()
    create_course(vault, "Courses", "Physics")
    result = convert(FIXTURES / "two_pages.pdf", "Physics", vault, settings)
    with result.markdown_path.open(encoding="utf-8", newline="") as stream:
        text = body_of(stream.read())
    assert {block.page for block in result.blocks} == {1, 2}
    assert all(text[block.md_start : block.md_end].strip() for block in result.blocks)
