import json
import time
from pathlib import Path

import pytest

from cockpit.ingest.convert import convert
from cockpit.ingest.models import IngestError
from cockpit.ingest.provenance import body_of, read_provenance
from cockpit.settings import Settings
from cockpit.vault.courses import create_course, parse_front_matter

FAKE = "fake_converters:Fake"


@pytest.fixture
def vault(tmp_path: Path) -> Path:
    root = tmp_path / "vault"
    root.mkdir()
    create_course(root, "Courses", "Physics")
    return root


@pytest.fixture
def settings(tmp_path: Path) -> Settings:
    return Settings(data_dir=tmp_path / "data", ingest_timeout_seconds=60)


def make_source(tmp_path: Path, name: str, content: bytes = b"%PDF-1.4 sample") -> Path:
    folder = tmp_path / "inbox"
    folder.mkdir(exist_ok=True)
    path = folder / name
    path.write_bytes(content)
    return path


def read_text(path: Path) -> str:
    with path.open(encoding="utf-8", newline="") as stream:
        return stream.read()


def test_spans_match_block_text_byte_for_byte(vault, settings, tmp_path):
    result = convert(
        make_source(tmp_path, "lecture.pdf"), "Physics", vault, settings, converter=FAKE
    )
    body = body_of(read_text(result.markdown_path))
    assert "\r" not in body
    assert [body[b.md_start : b.md_end] for b in result.blocks] == [
        "# Wykład o entropii",
        "Pierwsza zasada: energia jest zachowana.",
        "- zażółć gęślą jaźń",
        "Koniec notatek.",
    ]
    assert [b.page for b in result.blocks] == [1, 1, 2, 2]
    assert result.blocks[0].self_ref == "#/texts/0"


def test_writes_vault_layout_and_front_matter(vault, settings, tmp_path):
    source = make_source(tmp_path, "Wykład 1: Łódź.pdf")
    result = convert(source, "Physics", vault, settings, converter=FAKE)
    sources = vault / "Courses" / "Physics" / "Sources"
    assert result.markdown_path == sources / "wyklad-1-lodz.md"
    assert result.source_path == sources / "_files" / "wyklad-1-lodz.pdf"
    assert result.source_path.read_bytes() == source.read_bytes()
    fields = parse_front_matter(read_text(result.markdown_path))
    assert fields["doc_id"] == result.doc_id
    assert fields["source_file"] == "Wykład 1: Łódź.pdf"
    assert fields["pages"] == "2"
    assert fields["parser"] == "fake 1.0"
    assert fields["ingested_at"]
    assert read_provenance(vault / ".cockpit" / "provenance" / f"{result.doc_id}.json") == (
        result.blocks
    )
    saved = json.loads(
        (vault / ".cockpit" / "docling" / f"{result.doc_id}.json").read_text("utf-8")
    )
    assert saved == {"name": "fake"}


def test_non_pdf_has_no_pages_or_boxes(vault, settings, tmp_path):
    result = convert(
        make_source(tmp_path, "notes.docx", b"docx"), "Physics", vault, settings, converter=FAKE
    )
    assert result.pages is None
    assert {b.page for b in result.blocks} == {None}
    assert all(b.bboxes == [] for b in result.blocks)


def test_slug_collisions_get_numeric_suffixes(vault, settings, tmp_path):
    names = []
    for index in range(3):
        source = make_source(tmp_path, "notes.pdf", f"%PDF variant {index}".encode())
        names.append(convert(source, "Physics", vault, settings, converter=FAKE).slug)
    assert names == ["notes", "notes-2", "notes-3"]


def test_reimport_is_a_noop_unless_forced(vault, settings, tmp_path):
    source = make_source(tmp_path, "lecture.pdf")
    first = convert(source, "Physics", vault, settings, converter=FAKE)
    before = read_text(first.markdown_path)
    again = convert(source, "Physics", vault, settings, converter=FAKE)
    assert again.skipped is True
    assert again.slug == first.slug
    assert again.blocks == first.blocks
    assert read_text(first.markdown_path) == before
    time.sleep(1.1)
    forced = convert(source, "Physics", vault, settings, converter=FAKE, force=True)
    assert forced.skipped is False
    assert forced.slug == first.slug
    assert read_text(first.markdown_path) != before
    assert len(list((vault / "Courses" / "Physics" / "Sources").glob("*.md"))) == 1


def test_course_path_cannot_escape_the_vault(vault, settings, tmp_path):
    source = make_source(tmp_path, "lecture.pdf")
    for course in ("../outside", "..", "a/b", "C:\\x"):
        with pytest.raises(ValueError):
            convert(source, course, vault, settings, converter=FAKE)
    assert not (vault.parent / "outside").exists()


def test_rejects_missing_course_file_type_and_oversize(vault, settings, tmp_path):
    with pytest.raises(IngestError, match="Course does not exist"):
        convert(make_source(tmp_path, "a.pdf"), "Chemistry", vault, settings, converter=FAKE)
    with pytest.raises(IngestError, match="Unsupported"):
        convert(make_source(tmp_path, "a.exe", b"x"), "Physics", vault, settings, converter=FAKE)
    small = Settings(data_dir=settings.data_dir, ingest_max_file_bytes=4)
    with pytest.raises(IngestError, match="size limit"):
        convert(make_source(tmp_path, "big.pdf", b"12345"), "Physics", vault, small, converter=FAKE)


def test_timeout_kills_the_child(vault, tmp_path, monkeypatch):
    heartbeat = tmp_path / "heartbeat"
    monkeypatch.setenv("FAKE_HEARTBEAT", str(heartbeat))
    settings = Settings(data_dir=tmp_path / "data", ingest_timeout_seconds=3)
    started = time.monotonic()
    with pytest.raises(IngestError, match="timed out"):
        convert(
            make_source(tmp_path, "slow.pdf"),
            "Physics",
            vault,
            settings,
            converter="fake_converters:Sleeper",
        )
    assert time.monotonic() - started < 30
    last = heartbeat.read_text(encoding="utf-8")
    time.sleep(0.5)
    assert heartbeat.read_text(encoding="utf-8") == last
    assert list((vault / "Courses" / "Physics" / "Sources").glob("*.md")) == []


def test_child_errors_become_ingest_errors(vault, settings, tmp_path):
    with pytest.raises(IngestError, match="RuntimeError"):
        convert(
            make_source(tmp_path, "a.pdf"),
            "Physics",
            vault,
            settings,
            converter="fake_converters:Crasher",
        )


def test_file_without_text_fails_instead_of_saving_an_empty_note(vault, settings, tmp_path):
    with pytest.raises(IngestError) as caught:
        convert(
            make_source(tmp_path, "slides.pptx", b"PK"),
            "Physics",
            vault,
            settings,
            converter="fake_converters:Blank",
        )
    assert caught.value.code == "no_text"
    assert not list((vault / "Courses" / "Physics" / "Sources").glob("*.md"))
