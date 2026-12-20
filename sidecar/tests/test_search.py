from pathlib import Path

import pytest

from cockpit.index.embedder import HashEmbedder
from cockpit.index.indexer import Indexer
from cockpit.index.schema import Meta
from cockpit.index.search import search
from cockpit.index.sources import source_items
from cockpit.index.store import IndexStore, index_dir
from cockpit.settings import Settings
from vault_files import add_source, make_vault

COURSES = {"Fizyka", "Chemia", "Biologia"}


@pytest.fixture
def indexed(tmp_path: Path):
    vault = make_vault(tmp_path)
    store = IndexStore(index_dir(tmp_path / "data", vault), Meta(model="m", dim=64))
    embedder = HashEmbedder(64)
    items = source_items(vault, "Courses", Settings(data_dir=tmp_path / "data"))
    Indexer(store, embedder).reindex_all(items)
    return store, embedder


def test_keyword_query_finds_the_right_chunk(indexed) -> None:
    store, embedder = indexed
    hits = search(store, embedder, "mitochondria", None, COURSES)
    assert hits[0].course == "Biologia"
    assert hits[0].title == "Komórka"
    assert "Mitochondria" in hits[0].text and hits[0].first_page == 1


def test_scope_excludes_other_courses_and_rejects_unknown(indexed) -> None:
    store, embedder = indexed
    hits = search(store, embedder, "energii kwas komórce", ["Chemia"], COURSES)
    assert {hit.course for hit in hits} == {"Chemia"}
    assert len({hit.course for hit in search(store, embedder, "energii kwas", None, COURSES)}) > 1
    with pytest.raises(ValueError):
        search(store, embedder, "x", ["Chemia' OR course != '"], COURSES)
    assert search(store, embedder, "x", [], COURSES) == []


def test_fts_ignores_diacritics_but_does_not_stem(indexed) -> None:
    store, _ = indexed
    chunks = store.table("chunks")

    def found(query: str) -> list[str]:
        return [row["course"] for row in chunks.search(query, query_type="fts").limit(5).to_list()]

    assert found("zrodlo") == found("źródło") == ["Fizyka"]
    assert found("slonce") == ["Fizyka"]
    assert found("slonca") == []


def test_sources_without_provenance_are_not_indexed(tmp_path: Path) -> None:
    vault = make_vault(tmp_path)
    doc_id = add_source(vault, "Fizyka", "Duplikat", ["Nowy tekst."])
    (vault / ".cockpit" / "provenance" / f"{doc_id}.json").unlink()
    assert len(source_items(vault, "Courses", Settings(data_dir=tmp_path))) == 3
