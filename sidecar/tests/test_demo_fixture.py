from pathlib import Path

import pytest

from cockpit.ingest.provenance import body_of, read_provenance
from cockpit.vault.courses import read_front_matter

VAULT = Path(__file__).resolve().parents[1] / "eval" / "demo_course" / "vault"
SOURCES = VAULT / "Courses" / "Demo" / "Sources"
DOCS = sorted(SOURCES.glob("*.md"))


def provenance_of(markdown: Path) -> Path:
    return VAULT / ".cockpit" / "provenance" / f"{read_front_matter(markdown)['doc_id']}.json"


def test_demo_course_has_three_english_and_three_polish_documents() -> None:
    assert len(DOCS) == 6
    assert {path.stem for path in DOCS} == {
        "bazy-danych",
        "statystyka-opisowa",
        "systemy-operacyjne",
        "computer-networks",
        "probability-intro",
        "sorting-and-searching",
    }


@pytest.mark.parametrize("markdown", DOCS, ids=lambda path: path.stem)
def test_provenance_spans_hold(markdown: Path) -> None:
    body = body_of(markdown.read_text(encoding="utf-8"))
    pages = int(read_front_matter(markdown)["pages"])
    blocks = read_provenance(provenance_of(markdown))
    assert 2 <= pages <= 4
    assert [block.block_id for block in blocks] == [f"b{i:04d}" for i in range(1, len(blocks) + 1)]
    previous_end = 0
    for block in blocks:
        assert previous_end <= block.md_start < block.md_end <= len(body)
        assert body[block.md_start : block.md_end].strip()
        assert block.page is not None and 1 <= block.page <= pages
        previous_end = block.md_end
    assert [block.page for block in blocks] == sorted(block.page for block in blocks)
    assert {block.page for block in blocks} == set(range(1, pages + 1))


@pytest.mark.parametrize("markdown", DOCS, ids=lambda path: path.stem)
def test_source_pdf_is_committed(markdown: Path) -> None:
    assert (SOURCES / "_files" / f"{markdown.stem}.pdf").is_file()


def test_documents_have_headings_a_table_a_formula_and_a_list() -> None:
    kinds = set()
    for path in DOCS:
        found = {block.kind for block in read_provenance(provenance_of(path))}
        assert "section_header" in found, path.stem
        kinds |= found
    texts = "\n".join(path.read_text(encoding="utf-8") for path in DOCS)
    assert "list_item" in kinds
    assert "P(A | B) = P(B | A) P(A) / P(B)" in texts
    assert "wariancja = suma (xi - średnia)^2 / n" in texts
    assert "Distribution" in texts and "Postać" in texts
